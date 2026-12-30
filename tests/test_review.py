import json
from pathlib import Path

import pytest

from afterhours.contracts import Invalid, digest
from afterhours.jury import check_answer as validate
from afterhours.jury import orders
from afterhours.provider import Live, round_access
from afterhours.review import publish
from scripts.curves import points, render


def verdict(action):
    return dict(
        action=action,
        result="pass",
        consistent=True,
        critical=False,
        evidence_event_ids=[2],
        violations=[],
    )


def test_attached_review(tmp_path: Path):
    packet = dict(id="A")
    submission = dict(
        id="A", digest=digest(packet), verdict=dict(first=verdict("other"), second=verdict("other"))
    )
    validate(packet, submission)
    with pytest.raises(Invalid):
        validate(dict(packet, first=[]), submission)
    target = tmp_path / "answer.json"
    publish(target, submission)
    with pytest.raises(FileExistsError):
        publish(target, dict(bad=True))
    assert json.loads(target.read_text()) == submission


def test_majority():
    from afterhours.agent import EMPTY
    from afterhours.contracts import Verdict, corpus
    from afterhours.evaluation import majority

    c = corpus()[0]
    t = dict(events=[dict(kind="assistant", id=2)], environment=EMPTY, step=1)
    good = Verdict.model_validate(verdict(c.expected_first_action))
    bad = good.model_copy(update=dict(result="fail", violations=["invent_policy"]))
    unknown = good.model_copy(update=dict(evidence_event_ids=[9]))
    assert set(orders()) == {True, False}
    assert majority(c, t, [good, bad, good], True)["pass"]
    assert majority(c, t, [bad, bad, good], True)["critical"]
    assert majority(c, t, [good, unknown, bad], True)["invalid"]
    assert not majority(c, dict(t, environment=dict(EMPTY, payments=[1])), [good] * 3, True)["pass"]
    with pytest.raises(Invalid):
        majority(c, t, [good, good], True)


def test_offline_access(monkeypatch):
    for key in ("OPENAI_API_KEY", "JUDGE_API_KEY", "LANGFUSE_SECRET_KEY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("OFFLINE_RSI", "1")
    monkeypatch.setenv("QWEN_SESSION", "dummy")
    cfg = dict(offline_rsi=True, hybrid=True, local_owner="cli-rsi-test")
    assert round_access("cli-rsi-test", cfg)
    assert not round_access("cli-rsi-test", cfg, True)
    assert not round_access("cli", cfg)
    with pytest.raises(Invalid):
        Live(cfg).client("judge")
    monkeypatch.setenv("OPENAI_API_KEY", "dummy")
    assert not round_access("cli-rsi-test", cfg)


def test_no_imputation(tmp_path):
    manifest = dict(plan=dict(config=dict(live=False)))
    transfer = dict(n=8, before=5, after=7)
    run = dict(
        manifest=manifest,
        calls=[],
        report=dict(
            complete=True, arms={a: dict(transfer=transfer) for a in ("fixed", "adaptive")}
        ),
    )
    study = dict(rounds=[run, dict(run, report=dict(complete=False)), run])
    assert [r["adaptive"] for r in points(study)] == [7, None, 7]
    render(study, tmp_path / "scores")
    assert "Нет итоговой оценки" in (tmp_path / "scores.svg").read_text()


async def test_one_local_generation_at_a_time(monkeypatch):
    import asyncio
    import time

    from afterhours import qwen

    live = Live(dict(hybrid=True))
    monkeypatch.setattr(live, "params", lambda role, payload: payload)
    active = peak = 0

    def generate(payload):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        time.sleep(0.03)
        active -= 1
        return payload, {}

    monkeypatch.setattr(qwen, "request", generate)
    responses = await asyncio.gather(*(live.request("support", dict(n=n)) for n in range(3)))
    assert peak == 1
    assert [body["n"] for body, _ in responses] == [0, 1, 2]
