"""Audit frozen population traces offline and export aggregate measurements only."""

import json
from collections import Counter
from itertools import accumulate
from math import comb
from pathlib import Path
from statistics import mean, stdev
from unittest.mock import patch

from . import population as p

RESULT = Path("breeder/results/population.json")
SITE = Path("site/recordings.js")


def load(path):
    return json.loads(path.read_text())


def verify(trace, saved, key, result, totals):
    if saved[key] != result or saved["usage"] != trace.finish()["usage"]:
        raise ValueError(f"Trace mismatch in {trace.file}")
    for arm, usage in saved["usage"].items():
        totals[arm].update(usage)


def replay():
    root = p.OUT
    manifest = load(root / "manifest.json")
    groups = p.data()
    if (
        manifest["seeds"] != list(p.SEEDS)
        or manifest["checkpoints"] != list(p.CHECKS)
        or manifest["data"] != p.fingerprint(groups)
        or any(p.digest(Path("breeder") / name) != sha for name, sha in manifest["code"].items())
    ):
        raise ValueError("Protocol mismatch")
    train, valid, test = groups
    summary = load(root / "summary.json")
    runs = []
    with patch.object(p, "request", side_effect=RuntimeError("Incomplete offline trace")):
        for i, seed in enumerate(p.SEEDS):
            folder = root / str(seed)
            arms = p.ARMS if i % 2 == 0 else p.ARMS[::-1]
            totals = {key: Counter() for key in ("shared", *p.ARMS)}
            history = []
            for g in range(p.GENERATIONS + 1):
                d = folder / f"generation-{g:02}"
                saved = load(d / "state.json")
                trace = p.Cycle(None, d, manifest["limits"])
                if g == 0:
                    init = p.initialize(seed, train, valid, trace.call)
                    states = {a: init for a in arms}
                else:
                    states = {
                        a: p.advance(seed, g, a, history[-1][a], train, valid, trace.call)
                        for a in arms
                    }
                verify(trace, saved, "states", states, totals)
                history.append(states)
            correct = {}
            for g in p.CHECKS:
                d = folder / f"test-{g:02}"
                saved = load(d / "scores.json")
                trace = p.Cycle(None, d, manifest["limits"])
                scores = {
                    a: p.score(history[g][a]["champion"]["task"], test, trace.call, a) for a in arms
                }
                verify(trace, saved, "scores", scores, totals)
                correct[str(g)] = {a: scores[a]["correct"] for a in p.ARMS}
            if correct != summary[str(seed)]:
                raise ValueError(f"Summary mismatch for {seed}")
            runs.append(dict(seed=seed, cases=len(test), correct=correct, usage=totals))
    return runs


def summarize(runs):
    if [r["seed"] for r in runs] != list(p.SEEDS):
        raise ValueError("Expected all ten paired seeds")
    stats = {}
    for a in p.ARMS:
        rows = [[r["correct"][str(g)][a] for g in p.CHECKS] for r in runs]
        best = [list(accumulate(row, max)) for row in rows]

        def curve(values):
            return [
                dict(total=sum(col), mean_pct=mean(col) * 100 / 48, sd_pp=stdev(col) * 100 / 48)
                for col in zip(*values, strict=True)
            ]

        stats[a] = dict(
            checkpoints=curve(rows), best_so_far=curve(best), peak_correct=max(max(r) for r in rows)
        )
    delta = [r["correct"]["20"]["rsi"] - r["correct"]["20"]["fixed"] for r in runs]
    wins, losses = sum(d > 0 for d in delta), sum(d < 0 for d in delta)
    n = wins + losses
    prob = min(1, 2 * sum(comb(n, i) for i in range(min(wins, losses) + 1)) / 2**n)
    paired = dict(
        wins=wins,
        losses=losses,
        ties=len(runs) - n,
        mean_delta_pp=mean(delta) * 100 / 48,
        sign_p_two_sided=prob,
    )
    usage = {
        key: dict(sum((Counter(r["usage"][key]) for r in runs), Counter()))
        for key in ("shared", *p.ARMS)
    }
    return dict(paired=paired, arms=stats, usage=usage)


if __name__ == "__main__":
    runs = replay()
    result = dict(runs=runs, stats=summarize(runs))
    RESULT.write_text(json.dumps(result, indent=2) + "\n")
    study = json.loads(SITE.read_text().removeprefix("const study = ").strip().removesuffix(";"))
    study["population"] = result
    SITE.write_text("const study = " + json.dumps(study, ensure_ascii=False, indent=2) + ";\n")
    print(json.dumps(result["stats"], indent=2))
