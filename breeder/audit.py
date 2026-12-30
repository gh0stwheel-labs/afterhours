"""Replay the selection and held-out evaluation from saved responses, offline."""

import json
import sys
from collections import Counter
from pathlib import Path

from .__main__ import DATA, digest, experiment, split


def audit(folder):
    report = json.loads((folder / "report.json").read_text())
    if report["stage"] != "complete" or report["data"] != digest(DATA):
        raise ValueError("Incomplete or incompatible report")
    for name, sha in report["code"].items():
        if digest(Path("breeder") / name) != sha:
            raise ValueError(name)
    trace = [json.loads(line) for line in (folder / "calls.jsonl").read_text().splitlines()]
    calls = iter(trace)
    tokens = Counter()
    counts = Counter()
    owner = "shared"

    def replay(system, user, kind, seed):
        call = next(calls)
        if (kind, seed, "stop") != (call["kind"], call["seed"], call["finish"]):
            raise ValueError("Trace mismatch")
        tokens[owner] += call["usage"]["total_tokens"]
        counts[owner] += 1
        return call["answer"]

    def verify(stage, history):
        nonlocal owner
        if stage == "complete" and json.loads(json.dumps(history)) != report["history"]:
            raise ValueError("History mismatch")
        if stage == "selection":
            owner = "fixed" if len(history["fixed"]) == len(history["rsi"]) else "rsi"
        elif stage == "frozen":
            owner = "test"

    train, test = split([json.loads(line) for line in DATA.read_text().splitlines()])

    # The first 12 calls score the common parent.
    def route(system, user, kind, seed):
        nonlocal owner
        if owner == "shared" and kind == "edit":
            owner = "fixed"
        return replay(system, user, kind, seed)

    experiment(train, test, route, verify)
    if (
        next(calls, None) is not None
        or len(trace) != report["calls"]
        or sum(tokens.values()) != report["tokens"]
    ):
        raise ValueError("Accounting mismatch")
    return dict(calls=dict(counts), tokens=dict(tokens))


if __name__ == "__main__":
    print(json.dumps(audit(Path(sys.argv[1])), indent=2))
