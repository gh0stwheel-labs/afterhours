import json

import pytest

from breeder import population as p


def test_paired_study(monkeypatch, tmp_path):
    monkeypatch.setattr(p, "OUT", tmp_path)
    monkeypatch.setattr(p, "SEEDS", (1000,))
    monkeypatch.setattr(p, "GENERATIONS", 2)
    monkeypatch.setattr(p, "CHECKS", (0, 2))
    limits = dict(
        CYCLE_CALLS=300,
        CYCLE_SECONDS=900,
        CYCLE_TOKENS=2000000,
        OUTPUT_TOKENS=4096,
        CONTEXT_TOKENS=32768,
    )
    groups = [
        [dict(id=str(i), text=f"test-{g}-{i}", label="refuse") for i in range(n)]
        for g, n in enumerate((12, 8, 48))
    ]
    seen = []

    def fake(key, body, remaining):
        user = body["messages"][1]["content"]
        if "test-2-" in user:
            assert (tmp_path / "1000/generation-02/state.json").is_file()
        answer = "refuse" if body["temperature"] == 0 else f"Rule {body['seed']}"
        seen.append(user)
        return dict(
            usage=dict(total_tokens=12),
            choices=[dict(finish_reason="stop", message=dict(content=answer))],
        )

    monkeypatch.setattr(p, "request", fake)
    p.execute(None, limits, groups)
    saved = len(seen)
    path = tmp_path / "1000/generation-02/state.json"
    state = json.loads(path.read_text())
    assert state["usage"]["fixed"]["meta"] == 0
    assert state["usage"]["rsi"]["meta"] > 0
    assert all(
        len(arm["population"]) == 10 and arm["champion"]["task"] == p.BASE
        for arm in state["states"].values()
    )
    path.unlink()
    p.execute(None, limits, groups)
    assert len(seen) == saved
    assert json.loads(path.read_text())["states"] == state["states"]
    ledger = p.Cycle(None, tmp_path / "limited", dict(limits, CYCLE_CALLS=2))
    ledger.call("fixed", "route", "system", "one", 42)
    with pytest.raises(RuntimeError, match="Cycle limit"):
        ledger.call("fixed", "route", "system", "two", 42)
