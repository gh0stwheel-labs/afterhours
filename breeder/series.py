"""Paired 12-round replications. Selection is frozen before any holdout inference."""

import hashlib
import json
import time
from dataclasses import asdict
from pathlib import Path

from .__main__ import (
    ACTIONS,
    ARMS,
    DATA,
    MODEL,
    SHA,
    START,
    digest,
    evaluate,
    local,
    request,
    split,
)
from .evolution import mutate_prompt, tournament

ROOT = Path("reports/series-01")
SEEDS = tuple(range(1000, 11000, 1000))
ROUNDS = 12


def cycle(seed, arm, train, test, call, save):
    parent = START
    score = evaluate(parent.task, train, call)
    rows = [dict(pair=asdict(parent), train=score)]
    for i in range(1, ROUNDS + 1):
        feedback = (
            "Available labels "
            + ", ".join(ACTIONS)
            + "\nTraining errors [text, predicted, target] "
            + json.dumps(score["errors"], ensure_ascii=False)
        )
        hyper = arm == "rsi" and i % 2 == 1

        def generate(prompt, s=seed + i):
            return call(
                "Edit the instruction. Output only the new instruction, in at most 55 words.",
                prompt,
                "edit",
                s,
            )

        child = mutate_prompt(parent, feedback, hyper, generate)
        trial = evaluate(child.task, train, call)
        winner, _ = tournament((child, trial["correct"]), (parent, score["correct"]))
        if winner is child:
            parent, score = child, trial
        rows.append(
            dict(
                pair=asdict(parent),
                train=score,
                proposal=asdict(child),
                candidate=trial,
                accepted=winner is child,
                hyper=hyper,
            )
        )
        save("selection", rows)
    save("frozen", rows)
    for row in rows:
        row["test"] = evaluate(row["pair"]["task"], test, call)
        save("evaluation", rows)
    save("complete", rows)
    return rows


def payload(system, user, kind, seed, limit):
    route = kind == "route"
    body = dict(
        model=MODEL,
        temperature=0 if route else 0.7,
        seed=seed,
        max_tokens=min(24 if route else 256, limit),
        messages=[dict(role="system", content=system), dict(role="user", content=user)],
    )
    if route:
        body["grammar"] = "root ::= " + " | ".join(map(json.dumps, ACTIONS))
    return body


def fingerprint(body):
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


def run(key, seed, arm, train, test, manifest, ctx):
    folder = ROOT / f"{seed}-{arm}"
    folder.mkdir(exist_ok=True)
    output = folder / "report.json"
    log = folder / "calls.jsonl"
    if output.exists() and json.loads(output.read_text())["stage"] == "complete":
        return
    records = [json.loads(s) for s in log.read_text().splitlines()] if log.exists() else []
    cache = {}
    index = tokens = hits = 0
    limits = manifest["limits"]
    start = time.monotonic() - (records[-1]["seconds"] if records else 0)
    print(seed, arm, "start", flush=True)

    def save(stage, rows):
        report = dict(
            seed=seed,
            arm=arm,
            stage=stage,
            rows=rows,
            calls=index,
            tokens=tokens,
            hits=hits,
            seconds=time.monotonic() - start,
        )
        temp = folder / "temp"
        temp.write_text(json.dumps(report, ensure_ascii=False))
        temp.replace(output)
        if stage == "complete":
            print(seed, arm, stage, index, tokens, flush=True)

    def call(system, user, kind, s):
        nonlocal index, tokens, hits
        body = payload(system, user, kind, s, limits["OUTPUT_TOKENS"])
        tag = fingerprint(body)
        if kind == "route" and tag in cache:
            hits += 1
            return cache[tag]
        if index < len(records):
            entry = records[index]
            if entry["tag"] != tag:
                raise ValueError("resume mismatch")
        else:
            remaining = limits["CYCLE_SECONDS"] - (time.monotonic() - start)
            if (
                index >= limits["CYCLE_CALLS"]
                or remaining <= 0
                or tokens + ctx > limits["CYCLE_TOKENS"]
            ):
                raise RuntimeError("Cycle limit")
            response = request(key, body, remaining)
            choice = response["choices"][0]
            entry = dict(
                tag=tag,
                seed=s,
                kind=kind,
                usage=response["usage"],
                finish=choice["finish_reason"],
                answer=choice["message"]["content"].strip(),
                seconds=time.monotonic() - start,
            )
            with log.open("a") as f:
                print(json.dumps(entry, ensure_ascii=False), file=f)
        index += 1
        tokens += entry["usage"]["total_tokens"]
        if entry["finish"] != "stop" or not entry["answer"]:
            raise ValueError("Incomplete generation")
        if kind == "route":
            cache[tag] = entry["answer"]
        return entry["answer"]

    cycle(seed, arm, train, test, call, save)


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
    ROOT.mkdir(exist_ok=True, parents=True)
    manifest = dict(
        model=MODEL,
        weights=SHA,
        server=digest(binary),
        data=digest(DATA),
        limits=limits,
        seeds=list(SEEDS),
        rounds=ROUNDS,
        code={p: digest(Path("breeder") / p) for p in ("series.py", "__main__.py", "evolution.py")},
    )
    path = ROOT / "manifest.json"
    if path.exists() and json.loads(path.read_text()) != manifest:
        raise ValueError("Series mismatch")
    path.write_text(json.dumps(manifest, indent=2))
    with local(binary, weights, ROOT, ctx) as key:
        for j, seed in enumerate(SEEDS):
            for arm in ARMS if j % 2 == 0 else ARMS[::-1]:
                run(key, seed, arm, train, test, manifest, ctx)


if __name__ == "__main__":
    main()
