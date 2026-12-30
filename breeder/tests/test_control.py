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
