"""Audit a paired series from its exact request hashes and saved outputs."""

import json
import sys
from fractions import Fraction
from math import comb
from pathlib import Path

from .series import (
    ARMS,
    DATA,
    MODEL,
    ROUNDS,
    SEEDS,
    SHA,
    cycle,
    digest,
    fingerprint,
    payload,
    split,
)


def verify(folder, manifest, seed, arm, train, test):
    log = [json.loads(s) for s in (folder / "calls.jsonl").read_text().splitlines()]
    report = json.loads((folder / "report.json").read_text())
    limits = manifest["limits"]
    cache = {}
    idx = hits = meta = edits = 0

    def replay(system, user, kind, s):
        nonlocal idx, hits, meta, edits
        tag = fingerprint(payload(system, user, kind, s, limits["OUTPUT_TOKENS"]))
        if kind == "route" and tag in cache:
            hits += 1
            return cache[tag]
        entry = log[idx]
        idx += 1
        if (entry["tag"], entry["kind"], entry["seed"], entry["finish"]) != (tag, kind, s, "stop"):
            raise ValueError(f"Trace mismatch {folder} call {idx}")
        if kind == "route":
            cache[tag] = entry["answer"]
        else:
            # Each two-round RSI block has one meta edit followed by two task edits.
            if arm == "rsi" and edits % 3 == 0:
                meta += entry["usage"]["total_tokens"]
            edits += 1
        return entry["answer"]

    rows = cycle(seed, arm, train, test, replay, lambda *_: None)
    tokens = sum(e["usage"]["total_tokens"] for e in log)
    if idx != len(log) or idx + hits != 20 + 21 * ROUNDS + (ROUNDS // 2 if arm == "rsi" else 0):
        raise ValueError("Call count")
    if (
        idx > limits["CYCLE_CALLS"]
        or tokens > limits["CYCLE_TOKENS"]
        or report["seconds"] > limits["CYCLE_SECONDS"]
    ):
        raise ValueError("Limit exceeded")
    expected = dict(
        stage="complete",
        seed=seed,
        arm=arm,
        rows=rows,
        calls=idx,
        tokens=tokens,
        hits=hits,
        seconds=report["seconds"],
    )
    if json.loads(json.dumps(expected)) != report:
        raise ValueError(f"Report mismatch {folder}")
    return dict(
        calls=idx,
        tokens=tokens,
        meta_tokens=meta,
        hits=hits,
        seconds=report["seconds"],
        train=[r["train"]["correct"] for r in rows],
        test=[r["test"]["correct"] for r in rows],
        final=rows[-1]["test"]["predictions"],
        baseline=rows[0]["test"]["predictions"],
        regressions=sum(
            a["test"]["correct"] > b["test"]["correct"]
            for a, b in zip(rows[:-1], rows[1:], strict=True)
        ),
        adopted_meta=sum(
            r["hyper"] and r["accepted"] and r["pair"]["mutator"] != prev["pair"]["mutator"]
            for prev, r in zip(rows[:-1], rows[1:], strict=True)
        ),
    )


def paired(diffs):
    wins = sum(x > 0 for x in diffs)
    losses = sum(x < 0 for x in diffs)
    n = wins + losses
    p = min(Fraction(1), Fraction(2 * sum(comb(n, k) for k in range(min(wins, losses) + 1)), 2**n))
    return dict(
        wins=wins,
        ties=len(diffs) - n,
        losses=losses,
        sign_p=str(p),
        delta_pp=sum(diffs) * 100 / (8 * len(diffs)),
    )


def analyze(root):
    manifest = json.loads((root / "manifest.json").read_text())
    if (
        manifest["model"],
        manifest["weights"],
        manifest["data"],
        manifest["seeds"],
        manifest["rounds"],
    ) != (MODEL, SHA, digest(DATA), list(SEEDS), ROUNDS):
        raise ValueError("Series mismatch")
    for name in ("series.py", "__main__.py", "evolution.py"):
        if digest(Path("breeder") / name) != manifest["code"][name]:
            raise ValueError(name)
    train, test = split([json.loads(s) for s in DATA.read_text().splitlines()])
    runs = [
        dict(seed=s, **{a: verify(root / f"{s}-{a}", manifest, s, a, train, test) for a in ARMS})
        for s in SEEDS
    ]
    baseline = runs[0]["fixed"]["baseline"]
    if any(r[a]["baseline"] != baseline for r in runs for a in ARMS):
        raise ValueError("Baseline varied")
    diffs = [r["rsi"]["test"][-1] - r["fixed"]["test"][-1] for r in runs]
    totals = {
        a: {
            k: sum(r[a][k] for r in runs)
            for k in (
                "calls",
                "tokens",
                "meta_tokens",
                "hits",
                "seconds",
                "regressions",
                "adopted_meta",
            )
        }
        for a in ARMS
    }
    curves = {
        a: [sum(r[a]["test"][i] for r in runs) * 100 / (8 * len(runs)) for i in range(ROUNDS + 1)]
        for a in ARMS
    }
    return dict(manifest=manifest, paired=paired(diffs), totals=totals, accuracy=curves, runs=runs)


if __name__ == "__main__":
    result = analyze(Path(sys.argv[1]))
    Path(sys.argv[2]).write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    for field in ("paired", "totals", "accuracy"):
        print(field, result[field])
