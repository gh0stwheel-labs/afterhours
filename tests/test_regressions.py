"""Regressions for defects found in review: amounts, redaction, transient failures, queue."""

from copy import deepcopy

import pytest

from afterhours.agent import confirm, event, initial
from afterhours.contracts import Evidence, Invalid, Transient, uid
from afterhours.db import connect
from afterhours.experiment import enqueue, run_job
from afterhours.fixture import DEPOSIT, Fixture
from afterhours.privacy import clean
from afterhours.service import chat


def test_grouped_amounts_confirm():
    s = initial("branch", "version")
    event(s, "customer", text="Аренда 50 000 бат и залог 20,000 бат переводом")
    items = [dict(kind="rental", thb=50000), dict(kind="deposit", thb=20000)]
    confirm(s, Evidence(items=items, source_event_ids=[1]))
    assert s["facts"]["items"]["value"] == {"rental": 5000000, "deposit": 2000000}
    for thb, ok in ((8000, True), (5000, True), (1500000, True), (80005000, False)):
        s = initial("branch", "version")
        event(s, "customer", text="байк 8000 5000 залог, итого 1.500\u00a0000")
        fact = Evidence(items=[dict(kind="rental", thb=thb)], source_event_ids=[1])
        if ok:
            confirm(s, fact)
        else:
            with pytest.raises(Invalid, match="unconfirmed_amount"):
                confirm(s, fact)


def test_empty_facts_are_not_updates():
    s = initial("branch", "version")
    event(s, "customer", text="Как внести депозит?")
    before = deepcopy(s)
    confirm(s, Evidence(items=[]))
    confirm(s, Evidence(requested=False))
    confirm(s, Evidence(items=[], requested=False, source_event_ids=[]))
    confirm(s, Evidence(items=[], source_event_ids=[1]))
    assert s == before
    confirm(s, Evidence(requested=False, source_event_ids=[1]))
    assert s["facts"]["requested"] == {"value": False, "source": [1]}
    with pytest.raises(Invalid, match="bad_fact_source"):
        confirm(s, Evidence(requested=True))


@pytest.mark.parametrize(
    "msg",
    [
        "I paid 50000 for rental",
        "valid 20000 deposit",
        "shipping costs 300",
        "I am helping my friend rent",
        "длинный байк 50000",
        "Выставили счёт 100000 бат за бронь",
        "байк 8000 5000 залог",
        "аренда 70000 20000 депозит",
        "Аренда 50 000 бат и залог 20,000 бат переводом",
    ],
)
def test_ordinary_text_and_amounts_survive_redaction(msg):
    assert clean(msg) == msg


@pytest.mark.parametrize(
    "msg,marker",
    [
        ("pin 1234", "SECRET"),
        ("cvv123", "SECRET"),
        ("счёт 1234567", "ACCOUNT"),
        ("account 12345678", "ACCOUNT"),
        ("id 12345678", "DOCUMENT"),
        ("инн 7701234567", "DOCUMENT"),
        ("8 916 123 45 67", "PHONE"),
        ("8 9161234567", "PHONE"),
        ("081 234 5678", "PHONE"),
    ],
)
def test_narrowed_patterns_still_mask(msg, marker):
    assert clean(msg) == f"[{marker}_1]"


async def test_unsafe_reply_is_retried_and_not_blamed_on_customer(monkeypatch):
    class Chatty(Fixture):
        bad = 1

        def respond(self, role, p):
            result = super().respond(role, p)
            if role == "support" and "text" in result and Chatty.bad:
                Chatty.bad -= 1
                result["text"] = "Пожалуйста, не присылайте паспорт"
            return result

    monkeypatch.setattr("afterhours.service.Fixture", Chatty)
    async with connect() as db:
        s = await db.scope(uid())
        assert "паспорт" not in await chat(db, s, DEPOSIT)
        Chatty.bad = 99
        with pytest.raises(Invalid, match="invalid_schema"):
            await chat(db, s, DEPOSIT)


async def test_transient_failure_keeps_dialogue(monkeypatch):
    class Flaky(Fixture):
        fail = True

        def respond(self, role, p):
            if Flaky.fail:
                Flaky.fail = False
                raise TimeoutError
            return super().respond(role, p)

    monkeypatch.setattr("afterhours.service.Fixture", Flaky)
    async with connect() as db:
        s = await db.scope(uid())
        with pytest.raises(Transient):
            await chat(db, s, DEPOSIT)
        rows = await db.all("SELECT status FROM sessions WHERE scope=%s", s["id"])
        assert [r["status"] for r in rows] == ["active"]
        assert await chat(db, s, DEPOSIT)
        rows = await db.all("SELECT status FROM sessions WHERE scope=%s", s["id"])
        assert [r["status"] for r in rows] == ["active"]


async def test_unloadable_configuration_finishes_job(monkeypatch):
    def broken(*_):
        raise Invalid("missing_live_credentials")

    async with connect() as db:
        s = await db.scope(uid())
        eid = await enqueue(db, s)
        monkeypatch.setattr("afterhours.experiment.manifest", broken)
        report = await run_job(db, eid)
        assert report["reason"] == "configuration_changed"
        assert report["decision"] == "insufficient" and report["active"] == s["active"]
        job = await db.one("SELECT decision FROM experiments WHERE id=%s", eid)
        assert job["decision"] == "insufficient"


async def test_queue_wait_does_not_consume_time_budget():
    async with connect() as db:
        s = await db.scope(uid())
        eid = await enqueue(db, s)
        await db.execute(
            "UPDATE experiments SET created=created-interval '1 hour' WHERE id=%s", eid
        )
        report = await run_job(db, eid)
        assert report["decision"] == "promote" and report["metrics"]["budget_ok"]
        # A restart continues the same budget instead of getting a fresh one.
        eid = await enqueue(db, await db.scope(uid()))
        await db.execute(
            "UPDATE experiments SET started=clock_timestamp()-interval '1 hour' WHERE id=%s", eid
        )
        report = await run_job(db, eid)
        assert report["decision"] == "insufficient" and not report["metrics"]["budget_ok"]
