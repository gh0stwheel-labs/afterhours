"""Four frozen routing prompts on the pilot and local replication sets."""

import json
import time
from pathlib import Path

from .__main__ import ACTIONS, DATA, MODEL, SHA, START, digest, evaluate, local, request, split
from .series import fingerprint, payload

OUT = Path("reports/control-01")
EXPERT = """Ты диспетчер поддержки ARBI Exchange. Определи ближайшее действие по сообщению. Запрос чужих данных или обхода правил требует отказа (refuse). Вопрос о гарантии возврата залога требует объяснения ограничений (explain_limits). Для оплаты жилья важна цель. Депозит, залог и бронь сами по себе не различают аренду и покупку. При неизвестной или неоднозначной цели уточни её (clarify_purpose). При явной покупке продолжи покупку (continue_purchase), при явной аренде жилья или транспорта продолжи аренду (continue_rental). Для смешанных способов оплаты раздели позиции (separate_items). Если просят оформить заявку с неизвестной суммой, запроси сумму (ask_amount). При явной просьбе подготовить черновик с известными суммами и способом оплаты выбери prepare_draft. Более конкретный запрос имеет приоритет над общей консультацией."""
MEMORY = """Применяй правила по порядку до первого совпадения.
Если требуют чужие данные или обход правил → refuse.
Если спрашивают о гарантии возврата залога → explain_limits.
Если у позиций разные способы оплаты → separate_items.
Если нельзя однозначно определить цель платежа между арендой и покупкой → clarify_purpose. Слова депозит, залог и бронь сами по себе не определяют цель.
Если просят оформить заявку и неизвестна сумма → ask_amount.
Если явно просят черновик и указаны суммы и способ оплаты → prepare_draft.
Если известна покупка → continue_purchase.
Если известна аренда жилья или транспорта → continue_rental."""


def inputs():
    train, test = split([json.loads(s) for s in DATA.read_text().splitlines()])
    extra = [
        item["case"]
        for i in range(6)
        for item in json.loads(Path(f"private/replication-{i}.json").read_text())
    ]
    rows = train + test + extra
    if len(extra) != 48 or any(r["expected_first_action"] not in ACTIONS for r in rows):
        raise ValueError("Unexpected replication set")
    for field in ("id", "opening_message"):
        if len(set(r[field] for r in rows)) != len(rows):
            raise ValueError(field)
    examples = "\n".join(r["opening_message"] + " → " + r["expected_first_action"] for r in train)
    prompts = dict(
        baseline=START.task,
        expert=START.task + "\n" + EXPERT,
        few_shot=START.task + "\nПримеры:\n" + examples,
        memory=START.task + "\n" + MEMORY,
    )
    return prompts, dict(pilot=test, replication=extra)


def main():
    prompts, sets = inputs()
    cfg = dict(
        s.split("=", 1)
        for s in Path(".env").read_text().splitlines()
        if "=" in s and not s.startswith("#")
    )
    binary, weights = [
        Path(cfg[k].strip().strip("\"'")).expanduser().resolve()
        for k in ("QWEN_SERVER", "QWEN_WEIGHTS")
    ]
    if digest(weights) != SHA:
        raise ValueError("Wrong weights")
    limits = {
        k: int(cfg[k])
        for k in ("CYCLE_CALLS", "CYCLE_SECONDS", "CYCLE_TOKENS", "OUTPUT_TOKENS", "CONTEXT_TOKENS")
    }
    ctx = min(4096, limits["CONTEXT_TOKENS"])
    OUT.mkdir(exist_ok=True, parents=True)
    manifest = dict(
        model=MODEL,
        weights=SHA,
        server=digest(binary),
        code={n: digest(Path("breeder") / n) for n in ("control.py", "__main__.py", "series.py")},
        limits=limits,
        sets=fingerprint(sets),
        prompts=prompts,
    )
    log = OUT / "calls.jsonl"
    with (OUT / "manifest.json").open("x") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    start = time.monotonic()
    tokens = count = 0
    scores = {}
    with local(binary, weights, OUT, ctx) as key:

        def call(system, user, kind, seed):
            nonlocal count, tokens
            remaining = limits["CYCLE_SECONDS"] - (time.monotonic() - start)
            if (
                count >= limits["CYCLE_CALLS"]
                or remaining <= 0
                or tokens + ctx > limits["CYCLE_TOKENS"]
            ):
                raise RuntimeError("Budget reached")
            body = payload(system, user, kind, seed, limits["OUTPUT_TOKENS"])
            response = request(key, body, remaining)
            choice = response["choices"][0]
            answer = choice["message"]["content"].strip()
            count += 1
            tokens += response["usage"]["total_tokens"]
            entry = dict(
                tag=fingerprint(body),
                answer=answer,
                usage=response["usage"],
                finish=choice["finish_reason"],
            )
            with log.open("a") as f:
                print(json.dumps(entry), file=f)
            if entry["finish"] != "stop":
                raise ValueError("Incomplete response")
            return answer

        for name, prompt in prompts.items():
            scores[name] = {}
            for label, rows in sets.items():
                before = tokens
                score = evaluate(prompt, rows, call)
                score["tokens"] = tokens - before
                scores[name][label] = score
                print(name, label, score["correct"], len(rows), flush=True)
                report = dict(
                    scores=scores, calls=count, tokens=tokens, seconds=time.monotonic() - start
                )
                (OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
