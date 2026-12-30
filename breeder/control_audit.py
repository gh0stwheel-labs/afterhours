"""Replay both English instruction runs and export aggregate scores only."""

import json
from pathlib import Path

from .control import OUT, classify, fingerprint, inputs, payload


def audit(folder, translated):
    prompts, sets = inputs()
    if translated:
        translations = json.loads(Path("private/control-en.json").read_text())
        sets = {
            name: [dict(r, opening_message=translations[r["id"]]) for r in rows]
            for name, rows in sets.items()
        }
    manifest = json.loads((folder / "manifest.json").read_text())
    report = json.loads((folder / "report.json").read_text())
    if manifest["prompts"] != prompts or manifest["sets"] != fingerprint(sets):
        raise ValueError("Dataset or prompts changed")
    trace = [json.loads(s) for s in (folder / "calls.jsonl").read_text().splitlines()]
    calls = iter(trace)
    tokens = 0

    def replay(system, user, kind, seed):
        nonlocal tokens
        entry = next(calls)
        body = payload(system, user, kind, seed, manifest["limits"]["OUTPUT_TOKENS"])
        if entry["tag"] != fingerprint(body) or entry["finish"] != "stop":
            raise ValueError("Invalid trace")
        tokens += entry["usage"]["total_tokens"]
        return entry["answer"]

    result = {}
    for name, system in prompts.items():
        result[name] = {}
        for group, rows in sets.items():
            before = tokens
            score = classify(system, rows, replay)
            score["tokens"] = tokens - before
            if score != report["scores"][name][group]:
                raise ValueError("Score mismatch")
            result[name][group] = score["correct"]
    if (
        next(calls, None)
        or len(trace) != 224
        or report["calls"] != 224
        or report["tokens"] != tokens
    ):
        raise ValueError("Accounting mismatch")
    return dict(correct=result, tokens=tokens, seconds=report["seconds"], calls=len(trace))


if __name__ == "__main__":
    results = dict(ru=audit(OUT, False), en=audit(Path("reports/control-translated"), True))
    print(results)
    Path("breeder/results/control-en.json").write_text(json.dumps(results, indent=2) + "\n")
