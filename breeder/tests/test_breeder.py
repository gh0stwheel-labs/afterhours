import json
from copy import deepcopy

import pytest

from breeder.__main__ import DATA, START, evaluate, experiment, split
from breeder.evolution import Pair, mutate_prompt, tournament


def dataset():
    return [json.loads(line) for line in DATA.read_text().splitlines()]


def test_split():
    rows = dataset()
    rows[-1]["group_id"] = rows[0]["group_id"]
    with pytest.raises(ValueError):
        split(rows)


def test_feedback_and_holdout():
    train, test = split(dataset())
    hidden = {r["opening_message"] for r in test}
    stages = []
    calls = []

    def call(system, user, kind, seed):
        if not stages or "frozen" not in stages:
            assert all(s not in user for s in hidden)
        calls.append(kind)
        return "refuse" if kind == "route" else f"prompt-{len(calls)}"

    snapshots = []

    def save(stage, history):
        stages.append(stage)
        snapshots.append(deepcopy(history))

    experiment(train, test, call, save)
    assert stages[-1] == "complete"
    assert len(calls) == 275
    assert calls.count("edit") == 15
    result = snapshots[-1]
    assert all(r["pair"]["mutator"] == START.mutator for r in result["fixed"])
    assert len({r["pair"]["mutator"] for r in result["rsi"]}) == 4
    assert all(r["test"]["correct"] == 1 for arm in result.values() for r in arm)
    assert all("test" not in r for arm in snapshots[stages.index("frozen")].values() for r in arm)


def test_recursive_mutation():
    prompts = []

    def generate(prompt):
        prompts.append(prompt)
        return f"v{len(prompts)}!"

    child = mutate_prompt(START, "errors", True, generate)
    assert child == Pair("v2!", "v1!")
    assert child.mutator in prompts[1]
    mutate_prompt(child, "errors", True, generate)
    assert child.mutator in prompts[2]
    assert tournament((child, 1), (START, 2))[0] == START
    assert tournament((child, 2), (START, 2))[0] == child


def test_invalid_prediction_aborts():
    with pytest.raises(ValueError):
        evaluate("task", dataset(), lambda *args: "refuse or ask_amount")
