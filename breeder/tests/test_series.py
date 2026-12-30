import json
from xml.etree import ElementTree

from breeder.analyze import paired
from breeder.plots import curves, endpoints
from breeder.series import DATA, ROUNDS, cycle, split


def test_paired():
    assert paired([0] * 10)["sign_p"] == "1"
    assert paired([1] * 6 + [0] * 4)["sign_p"] == "1/32"
    assert paired([-1] * 10)["delta_pp"] == -12.5
    assert paired([2, -1, 0])["ties"] == 1


def test_rounds():
    train, test = split([json.loads(s) for s in DATA.read_text().splitlines()])
    for arm in ("fixed", "rsi"):
        calls = []
        stages = []

        def call(system, user, kind, s, stages=stages, calls=calls):
            if any(t["opening_message"] in user for t in test):
                assert "frozen" in stages
            calls.append((kind, s))
            return "refuse" if kind == "route" else "edit"

        rows = cycle(
            1000, arm, train, test, call, lambda stage, rows, stages=stages: stages.append(stage)
        )
        assert len(rows) == ROUNDS + 1
        assert len(calls) == (278 if arm == "rsi" else 272)
        assert {s for k, s in calls if k == "edit"} == set(range(1001, 1013))


def test_charts():
    data = dict(
        accuracy=dict(fixed=[50] * 13, rsi=[50] * 13),
        paired=paired([0] * 10),
        runs=[dict(seed=i, fixed=dict(test=[4]), rsi=dict(test=[4])) for i in range(10)],
    )
    for plot in (curves, endpoints):
        ElementTree.fromstring(plot(data))


def test_series_artifacts():
    from pathlib import Path

    data = json.loads(Path("breeder/results/series-01.json").read_text())
    runs = data["runs"]
    assert len({r["seed"] for r in runs}) == len(runs) == 10
    assert data["paired"] == paired([r["rsi"]["test"][-1] - r["fixed"]["test"][-1] for r in runs])
    for arm in ("fixed", "rsi"):
        assert data["accuracy"][arm] == [
            sum(r[arm]["test"][i] for r in runs) * 100 / 80 for i in range(13)
        ]
    for name, plot in (("generations", curves), ("seeds", endpoints)):
        svg = Path(f"site/qwen-{name}.svg").read_text()
        ElementTree.fromstring(svg)
        assert plot(data) == svg
