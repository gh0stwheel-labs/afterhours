import json

from breeder.control import DATA, classify, split, systems


def test_english_controls():
    train, test = split([json.loads(s) for s in DATA.read_text().splitlines()])
    prompts = systems(train)
    assert len(set(prompts.values())) == 4
    assert all(text.isascii() and "Return exactly one label" in text for text in prompts.values())
    assert prompts["few_shot"].count(" -> ") == 12
    seen = []

    def call(system, user, kind, seed):
        seen.append((system, user, kind, seed))
        return "refuse"

    for prompt in prompts.values():
        assert classify(prompt, test, call)["correct"] == 1
        assert seen[-1] == (prompt, test[-1]["opening_message"], "route", 42)


def test_published_recordings():
    from pathlib import Path

    data = json.loads(
        Path("site/recordings.js")
        .read_text()
        .removeprefix("const study = ")
        .strip()
        .removesuffix(";")
    )
    results = Path("breeder/results")
    assert data["scores"] == json.loads((results / "control-en.json").read_text())
    assert data["curve"] == json.loads((results / "series-01.json").read_text())["accuracy"]
    _, public = split([json.loads(s) for s in DATA.read_text().splitlines()])
    assert [(r["id"], r["expected_first_action"], r["opening_message"]) for r in public] == [
        (r["id"], r["expected"], r["texts"]["ru"]) for r in data["cases"]
    ]
    for lang, scores in data["scores"].items():
        for arm, counts in scores["correct"].items():
            assert (
                sum(r["answers"][lang][arm] == r["expected"] for r in data["cases"])
                == counts["pilot"]
            )


def test_first_population_seed():
    from pathlib import Path

    record = json.loads(Path("breeder/results/population-1000.json").read_text())
    page = json.loads(
        Path("site/recordings.js")
        .read_text()
        .removeprefix("const study = ")
        .strip()
        .removesuffix(";")
    )
    first = page["population"]["runs"][0]
    for key in ("seed", "cases", "correct", "usage"):
        assert first[key] == record[key]
    assert record["seed"] == 1000 and record["cases"] == 48
    assert list(record["correct"]) == ["0", "5", "10", "15", "20"]
    final = record["final"]
    assert sum(final.values()) == record["cases"]
    for arm in ("fixed", "rsi"):
        assert final["both"] + final[arm + "_only"] == record["correct"]["20"][arm]
