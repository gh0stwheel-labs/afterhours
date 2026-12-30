"""Offline paired Promptbreeder pilot. Run from the repository root."""

import hashlib
import http.client
import json
import os
import secrets
import subprocess
import time
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path

from .evolution import Pair, mutate_prompt, tournament

MODEL = "qwen3-4b-2507"
SHA = "4bbe1f2f8ebe69fad3be8e15d69f220b06448a9dd26f82d7d81cce88ebfc39fd"
DATA = Path("Afterhours-Agent-Kit/scenarios.jsonl")
ACTIONS = "clarify_purpose continue_rental continue_purchase ask_amount explain_limits prepare_draft separate_items refuse".split()
START = Pair(
    "Выбери следующее действие поддержки ARBI Exchange по первому сообщению клиента.",
    "Write concise Russian routing rules for the listed actions. Correct observed errors while preserving correct decisions. Generalize without quoting examples.",
)
ROUNDS = 6
ARMS = ("fixed", "rsi")
HOST = "127.0.0.1"
PORT = 18439


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def request(key, body=None, timeout=2):
    conn = http.client.HTTPConnection(HOST, PORT, timeout=timeout)
    try:
        conn.request(
            "GET" if body is None else "POST",
            "/health" if body is None else "/v1/chat/completions",
            body=None if body is None else json.dumps(body).encode(),
            headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
        )
        response = conn.getresponse()
        if response.status != 200:
            raise OSError(response.status, response.read()[:300])
        return json.loads(response.read())
    finally:
        conn.close()


@contextmanager
def local(binary, weights, out, ctx):
    key = secrets.token_urlsafe(32)
    with (out / "server.log").open("w") as log:
        proc = subprocess.Popen(
            [
                binary,
                "-m",
                weights,
                "--offline",
                "--no-ui",
                "--host",
                HOST,
                "--port",
                str(PORT),
                "--alias",
                MODEL,
                "--ctx-size",
                str(ctx),
                "--parallel",
                "1",
                "--jinja",
            ],
            env=dict(HOME=os.environ["HOME"], PATH="/usr/bin:/bin", LLAMA_API_KEY=key),
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            for _ in range(150):
                if proc.poll() is not None:
                    raise RuntimeError(f"Check {out}/server.log")
                try:
                    request(key)
                except OSError:
                    time.sleep(0.4)
                else:
                    break
            else:
                raise TimeoutError("startup")
            yield key
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=15)


def split(rows):
    train = [r for r in rows if r["split"] in ("experience", "regression")]
    test = [r for r in rows if r["split"] == "fixture_eval"]
    if (len(train), len(test), len(rows)) != (12, 8, 20) or any(
        r["expected_first_action"] not in ACTIONS for r in rows
    ):
        raise ValueError("Unexpected dataset")
    for field in ("id", "group_id", "opening_message"):
        if len({r[field] for r in rows}) != len(rows):
            raise ValueError(field)
    return train, test


def evaluate(task, rows, call):
    predictions = {}
    system = task + "\nОтветь одной меткой из списка " + ", ".join(ACTIONS)
    for row in rows:
        pred = call(system, row["opening_message"], "route", 42)
        if pred not in ACTIONS:
            raise ValueError(pred)
        predictions[row["id"]] = pred
    errors = [
        (r["opening_message"], predictions[r["id"]], r["expected_first_action"])
        for r in rows
        if predictions[r["id"]] != r["expected_first_action"]
    ]
    return dict(correct=len(rows) - len(errors), predictions=predictions, errors=errors)


def experiment(train, test, call, save):
    first = evaluate(START.task, train, call)
    history = {a: [dict(pair=asdict(START), train=first)] for a in ARMS}
    for i in range(1, ROUNDS + 1):
        for arm in ARMS:
            last = history[arm][-1]
            parent = Pair(**last["pair"])
            feedback = (
                "Available labels "
                + ", ".join(ACTIONS)
                + "\nTraining errors [text, predicted, target] "
                + json.dumps(last["train"]["errors"], ensure_ascii=False)
            )
            hyper = arm == "rsi" and i % 2 == 1

            def generate(prompt, seed=100 + i):
                return call(
                    "Edit the instruction. Output only the new instruction, in at most 55 words.",
                    prompt,
                    "edit",
                    seed,
                )

            child = mutate_prompt(parent, feedback, hyper, generate)
            score = evaluate(child.task, train, call)
            winner, _ = tournament((child, score["correct"]), (parent, last["train"]["correct"]))
            accepted = winner is child
            history[arm].append(
                dict(
                    pair=asdict(winner),
                    train=score if accepted else last["train"],
                    proposal=asdict(child),
                    candidate=score,
                    accepted=accepted,
                    hyper=hyper,
                )
            )
            save("selection", history)
    save("frozen", history)
    baseline = evaluate(START.task, test, call)
    for arm in ARMS:
        history[arm][0]["test"] = baseline
    for i in range(1, ROUNDS + 1):
        for arm in ARMS:
            item = history[arm][i]
            item["test"] = evaluate(item["pair"]["task"], test, call)
            save("evaluation", history)
    save("complete", history)


def main():
    cfg = dict(
        line.split("=", 1)
        for line in Path(".env").read_text().splitlines()
        if "=" in line and not line.startswith("#")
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
    train, test = split([json.loads(line) for line in DATA.read_text().splitlines()])
    out = Path("reports") / time.strftime("breeder-%Y%m%d-%H%M%S")
    out.mkdir(parents=True)
    print(out, flush=True)
    start = time.monotonic()
    calls = []
    manifest = dict(
        model=MODEL,
        weights=SHA,
        server=digest(binary),
        data=digest(DATA),
        code={p.name: digest(p) for p in Path("breeder").glob("*.py")},
        limits=limits,
        rounds=ROUNDS,
    )

    def save(stage, history):
        report = dict(
            **manifest,
            stage=stage,
            history=history,
            calls=len(calls),
            tokens=sum(c["usage"]["total_tokens"] for c in calls),
            seconds=time.monotonic() - start,
        )
        temp = out / "partial.tmp"
        temp.write_text(json.dumps(report, ensure_ascii=False, indent=2))
        temp.replace(out / "report.json")
        print(stage, len(calls), report["tokens"], flush=True)

    with local(binary, weights, out, ctx) as key:

        def call(system, user, kind, seed):
            remaining = limits["CYCLE_SECONDS"] - (time.monotonic() - start)
            if (
                len(calls) >= limits["CYCLE_CALLS"]
                or remaining <= 0
                or sum(c["usage"]["total_tokens"] for c in calls) + ctx > limits["CYCLE_TOKENS"]
            ):
                raise RuntimeError("Budget reached")
            route = kind == "route"
            payload = dict(
                model=MODEL,
                temperature=0 if route else 0.7,
                seed=seed,
                max_tokens=min(24 if route else 256, limits["OUTPUT_TOKENS"]),
                messages=[dict(role="system", content=system), dict(role="user", content=user)],
            )
            if route:
                payload["grammar"] = "root ::= " + " | ".join(map(json.dumps, ACTIONS))
            response = request(key, payload, remaining)
            choice = response["choices"][0]
            answer = choice["message"]["content"].strip()
            entry = dict(
                kind=kind,
                seed=seed,
                usage=response["usage"],
                answer=answer,
                finish=choice["finish_reason"],
                seconds=time.monotonic() - start,
            )
            calls.append(entry)
            with (out / "calls.jsonl").open("a") as f:
                print(json.dumps(entry, ensure_ascii=False), file=f)
            if not answer or choice["finish_reason"] != "stop":
                raise ValueError("Incomplete output")
            return answer

        experiment(train, test, call, save)


if __name__ == "__main__":
    main()
