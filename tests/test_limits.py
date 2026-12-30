from decimal import Decimal

import pytest

from afterhours.contracts import Invalid, uid
from afterhours.db import connect
from afterhours.experiment import enqueue, inspect, run_job
from afterhours.fixture import Fixture
from afterhours.provider import authorized, price, profile


def test_prices():
    cfg = {"prices": {"a": {"input": "1", "output": "5", "cached": "0.05", "write": "1.25"}}}
    assert price(cfg, "a", 1000, 100, 200, 400) == Decimal("0.00141")
    with pytest.raises(Invalid):
        price({"prices": {"a": {"input": "1", "output": "5"}}}, "a", 1000, 100, 1)


def test_disabled(monkeypatch):
    monkeypatch.setenv("LIVE_CLI", "0")
    monkeypatch.setenv("LIVE_CHAT", "0")
    monkeypatch.setenv("LIVE_DREAM", "0")
    assert not authorized("cli", False) and not authorized("cli", True)
    monkeypatch.setenv("OPENAI_API_KEY", "")
    with pytest.raises(Invalid):
        profile(True)


async def test_advisory_slots():
    async with connect() as first, connect() as second:
        async with first.slot("test", 1) as acquired, second.slot("test", 1) as blocked:
            assert acquired and not blocked
        async with second.slot("test", 1) as released:
            assert released


async def test_partial_measurements_and_retry(monkeypatch):
    class Retry(Fixture):
        first = True

        def respond(self, role, p):
            if self.first:
                self.first = False
                return {"raw": "invalid"}
            return super().respond(role, p)

    async with connect() as db:
        monkeypatch.setenv("CYCLE_CALLS", "35")
        s = await db.scope(uid())
        eid = await enqueue(db, s)
        result = await run_job(db, eid, Retry())
        assert result["usage"]["calls"] == 35
        assert not result["metrics"]["budget_ok"]
        assert result["active"] == s["active"] and result["decision"] == "insufficient"
        partial = await inspect(db, eid, s["id"])
        assert partial["trials"] and partial["pairs"]


async def test_reset_during_generation():
    async with connect() as db, connect() as reset:
        s = await db.scope(uid())

        class Reset(Fixture):
            async def request(self, role, payload):
                await reset.reset(s["id"], s["owner"])
                return await super().request(role, payload)

        eid = await enqueue(db, s)
        assert (await run_job(db, eid, Reset()))["decision"] == "cancelled"
        assert not await db.one("SELECT * FROM audit WHERE kind='promote' AND scope=%s", s["id"])


async def test_different_roles_only_touch_allowed_scope():
    async with connect() as db:
        a = await db.scope(uid())
        b = await db.scope(uid())
        with pytest.raises(Invalid):
            await db.memory(a["id"], b["active"])
        with pytest.raises(Invalid):
            await db.rollback(b["id"], a["active"])


async def test_chat_pinned_after_promotion():
    from afterhours.fixture import DEPOSIT
    from afterhours.service import chat

    async with connect() as db:
        s = await db.scope(uid())
        before = await chat(db, s, DEPOSIT)
        await run_job(db, await enqueue(db, s))
        active = await db.scope(s["owner"])
        assert await chat(db, active, DEPOSIT) == before
        await db.execute(
            "UPDATE sessions SET status='closed' WHERE scope=%s AND origin='chat'", s["id"]
        )
        assert await chat(db, active, DEPOSIT) != before
