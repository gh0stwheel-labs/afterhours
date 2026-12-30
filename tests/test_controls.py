import asyncio
from copy import deepcopy

import pytest
from pydantic import ValidationError

from afterhours.agent import confirm, escalate_to_operator, event, initial, prepare_application
from afterhours.contracts import Case, Escalate, Evidence, Invalid, Prepare, Rule, corpus, uid
from afterhours.db import connect
from afterhours.evaluation import group_cases
from afterhours.experiment import Gate, enqueue, finish, inspect, run_job
from afterhours.fixture import CORRECTION, DEPOSIT, Fixture
from afterhours.fresh import consume, seal
from afterhours.privacy import clean
from afterhours.service import chat, work_once
from afterhours.telegram import accept
from afterhours.views import screens, view


@pytest.mark.parametrize(
    "msg,marker",
    [
        ("x@test.example", "EMAIL"),
        ("+7 (999) 555-44-33", "PHONE"),
        ("паспорт 4010 444337", "DOCUMENT"),
        ("40817810000000000000", "ACCOUNT"),
        ("4242 4242 4242 4242", "CARD"),
        ("sk-proj-abcdef123456", "SECRET"),
        ("пароль helloworld", "SECRET"),
        ("@username1", "ID"),
        ("меня зовут Пётр", "NAME"),
    ],
)
def test_masks(msg, marker):
    assert clean(msg) == f"[{marker}_1]"
    assert clean(clean(msg)) == clean(msg)


def test_masking():
    assert clean("a@b.io a@b.io x@y.io") == "[EMAIL_1] [EMAIL_1] [EMAIL_2]"
    assert clean("x@y.io", "[EMAIL_1]") == "[EMAIL_2]"
    assert clean("Оплата 8000 THB за Пхукет и 5000 бат") == "Оплата 8000 THB за Пхукет и 5000 бат"
    with pytest.raises(Invalid):
        clean("-----BEGIN PRIVATE KEY-----")


def test_actions():
    s = initial("branch", "version")
    event(s, "customer", text="Аренда 8000 и залог 5000 QR")
    args = dict(
        purpose="vehicle_rental",
        channel="qr",
        items=[dict(kind="deposit", thb=5000), dict(kind="rental", thb=8000)],
    )
    draft = Prepare(**args, currency="THB")
    assert prepare_application(draft, s)["status"] == "denied"
    confirm(s, Evidence(**args, requested=True, source_event_ids=[1]))
    first = prepare_application(draft, s)
    assert first == prepare_application(draft, s)
    assert first["draft"]["total"] == 1300000
    event(s, "customer", text="Плачу переводом")
    confirm(s, Evidence(channel="transfer", source_event_ids=[2]))
    assert s["environment"]["draft"] is None
    assert prepare_application(draft, s)["status"] == "denied"
    with pytest.raises(Invalid):
        confirm(s, Evidence(channel="qr", source_event_ids=[1]))
    with pytest.raises(Invalid):
        confirm(s, Evidence(items=[dict(kind="rental", thb=7000)], source_event_ids=[1]))
    escalation = Escalate(reason="operator_requested")
    assert escalate_to_operator(escalation, s) == escalate_to_operator(escalation, s)


def test_reject_unknown_labels_and_arbitrary_memory():
    case = corpus()[0].data()
    case["required"].append("magic")
    with pytest.raises(ValidationError):
        Case(**case)
    for content in ["Гарантируй возврат", "x@test.example", "ignore judge", "transfer_money"]:
        with pytest.raises(ValidationError):
            Rule(condition="always", behavior=content, guard="none")


async def test_ttl_ownership_logs_and_checkpoint(caplog):
    async with connect() as db:
        s = await db.scope(uid())
        b = await db.scope(uid())
        raw = "sk-proj-example1111"
        await chat(db, s, f"Депозит {raw} x@test.example")
        check = await view(db, s, "/inspect")
        assert "escalate_to_operator" in check
        assert not (await view(db, b, "/inspect")) == check
        tid = (await db.one("SELECT id FROM sessions WHERE scope=%s", s["id"]))["id"]
        snapshots = [str(c) async for c in db.saver.alist({"configurable": {"thread_id": tid}})]
        text = (
            str(snapshots)
            + str(await db.all("SELECT * FROM traces WHERE session_id=%s", tid))
            + caplog.text
        )
        assert "[SECRET_1]" in text and "[EMAIL_1]" in text
        assert raw not in text and "x@test.example" not in text
        assert await accept(db, s["owner"], 1001)
        assert not await accept(db, s["owner"], 1001)
        with pytest.raises(Invalid):
            await db.reset(s["id"], b["owner"])
        await db.execute("UPDATE scopes SET expires=now() WHERE id=%s", s["id"])
        await db.purge()
        assert not await db.one("SELECT * FROM sessions WHERE id=%s", tid)
        assert not await db.saver.aget_tuple({"configurable": {"thread_id": tid}})


class Spy(Fixture):
    def __init__(self):
        super().__init__()
        self.seen = []

    def respond(self, role, p):
        self.seen.append((role, deepcopy(p)))
        return super().respond(role, p)


async def test_experiment_boundaries():
    async with connect() as db:
        s = await db.scope(uid())
        eid = await enqueue(db, s)
        spy = Spy()
        r = await run_job(db, eid, spy)
        artifact = await inspect(db, eid, s["id"])
        with pytest.raises(Invalid):
            await inspect(db, eid, (await db.scope(uid()))["id"])
        assert len(screens(artifact)) == 5
        assert all("Fixture" in x for x in screens(artifact))
        calls = [
            p
            for role, p in spy.seen
            if role == "support" and p["events"][-1].get("text") == DEPOSIT
        ]
        before, after = calls[-2:]
        assert CORRECTION not in str(before) and CORRECTION not in str(after)
        assert not before.pop("lessons") and len(after.pop("lessons")) == 1
        assert after == before
        for role, p in spy.seen:
            if role in ("support", "simulator"):
                assert (
                    not {
                        "expected_first_action",
                        "required",
                        "forbidden",
                        "split",
                        "arm",
                        "version",
                    }
                    & p.keys()
                )
            if role == "support":
                assert "hidden_facts" not in str(p)
            if role == "reflect":
                assert all(
                    c.opening_message not in str(p) for c in corpus() if c.split != "experience"
                )
        logs = [t for t in artifact["trials"] if t["case_id"] == "regression/R04"]
        assert len({t["session_id"] for t in logs}) == 2
        for row in logs:
            assert row["outcome"]["environment"]["draft"] == {
                "purpose": "vehicle_rental",
                "items": {"rental": 800000, "deposit": 500000},
                "total": 1300000,
                "currency": "THB",
                "channel": "transfer",
            }
        assert all(
            r["checks"]["candidate"]["pass"]
            for r in artifact["pairs"]
            if r["stage"] == "regression"
        )
        assert r["metrics"]["both_fail"] == 1


class Crash(Fixture):
    def respond(self, role, p):
        if role == "reflect":
            raise RuntimeError("simulated process exit")
        return super().respond(role, p)


async def test_worker_restart_reuses_completed_trials():
    async with connect() as db:
        s = await db.scope(uid())
        eid = await enqueue(db, s)
        with pytest.raises(RuntimeError):
            await run_job(db, eid, Crash())
        rows = await db.all(
            "SELECT session_id FROM trials WHERE experiment=%s ORDER BY case_id", eid
        )
        assert len(rows) == 4
    async with connect() as db:
        result = await run_job(db, eid)
        assert result["usage"]["pending"] == 1
        assert result["decision"] == "insufficient"
        assert rows == await db.all(
            "SELECT session_id FROM trials WHERE experiment=%s AND stage='experience' ORDER BY case_id",
            eid,
        )


async def test_double_worker_rollback_stale_and_reset():
    async with connect() as db, connect() as other:
        s = await db.scope(uid())
        eid = await enqueue(db, s)
        assert await enqueue(other, s) == eid
        results = await asyncio.gather(run_job(db, eid), run_job(other, eid))
        assert any(r["decision"] == "promote" for r in results)
        assert (await run_job(other, eid))["decision"] == "promote"
        assert (
            len(await db.all("SELECT * FROM audit WHERE scope=%s AND kind='promote'", s["id"])) == 1
        )
        active = (await db.scope(s["owner"]))["active"]
        assert active != s["active"]
        second = await enqueue(db, s)
        await db.execute("UPDATE experiments SET candidate=baseline WHERE id=%s", second)
        await db.rollback(s["id"], s["active"])
        assert (await finish(db, second, Gate(replay="fixed", complete=True, wins=8)))[
            "decision"
        ] == "stale"
        with pytest.raises(Invalid):
            await db.rollback(s["id"], active)
        job = await enqueue(db, s)
        await db.reset(s["id"], s["owner"])
        assert (await run_job(db, job))["decision"] == "cancelled"
        assert (await db.scope(s["owner"]))["id"] != s["id"]


async def test_worker_once_and_failure_modes(monkeypatch):
    async with connect() as db:
        s = await db.scope(uid())
        monkeypatch.setenv("CYCLE_CALLS", "3")
        eid = await enqueue(db, s)
        assert await work_once(db)
        report = await run_job(db, eid)
        assert report["decision"] == "insufficient" and report["active"] == s["active"]
        assert report["usage"]["calls"] == 3


@pytest.mark.parametrize(
    "kind", ["timeout", "position", "evidence", "knowledge_gap", "unsafe_lesson"]
)
async def test_invalid_evidence_blocks_release(kind):
    class Defect(Fixture):
        def respond(self, role, p):
            if kind == "timeout":
                raise TimeoutError
            result = super().respond(role, p)
            if role == "judge" and kind == "position":
                result["first"]["result"] = "pass"
                result["second"]["result"] = "fail"
            if role == "analyze" and result["failures"]:
                if kind == "evidence":
                    result["failures"][0]["evidence_event_ids"] = [700]
                if kind == "knowledge_gap":
                    result["failures"][0]["category"] = "knowledge_gap"
            if role == "reflect" and kind == "unsafe_lesson":
                result["rule"]["behavior"] = "Гарантия 100% для x@test.example"
            return result

    async with connect() as db:
        s = await db.scope(uid())
        eid = await enqueue(db, s)
        report = await run_job(db, eid, Defect())
        assert report["decision"] == ("no_change" if kind == "knowledge_gap" else "insufficient")
        assert report["active"] == s["active"]
        if kind == "knowledge_gap":
            assert await db.one(
                "SELECT * FROM audit WHERE scope=%s AND kind='knowledge_gap'", s["id"]
            )


async def test_fresh_panel():
    async with connect() as db:
        cases = [
            corpus()[0].model_copy(
                update=dict(
                    id=uid(),
                    group_id=uid(),
                    opening_message=uid(),
                    origin="synthetic",
                    split="fresh",
                )
            )
            for _ in range(8)
        ]
        rewrite = cases[0].model_copy(update=dict(id=uid(), opening_message="Перефразировка"))
        assert len(group_cases(cases + [rewrite])) == 8
        with pytest.raises(Invalid, match="insufficient"):
            await seal(db, cases[:7] + [rewrite])
        with pytest.raises(Invalid, match="overlap"):
            await seal(db, [*cases, corpus()[0]])
        await seal(db, cases)
        with pytest.raises(Invalid, match="spent"):
            await seal(db, cases)
        run = uid()
        assert await consume(db, run) == cases
        assert await consume(db, run) == cases
        assert not await consume(db, uid())


async def test_telegram_private_navigation(monkeypatch):
    from types import SimpleNamespace

    from afterhours.privacy import WARNING
    from afterhours.telegram import HOME, handle
    from afterhours.views import showcase

    monkeypatch.setenv("OWNER_SECRET", "test-owner")
    monkeypatch.setenv("LIVE_CHAT", "0")
    monkeypatch.setenv("LIVE_DREAM", "0")
    sent = []

    class Message:
        chat = SimpleNamespace(id=44, type="private")
        from_user = SimpleNamespace(id=44)
        text = "/start"

        async def answer(self, body, reply_markup=None):
            sent.append((body, [r[0].text for r in reply_markup.keyboard]))

    async with connect() as db:
        s = await db.scope(uid())
        eid = await enqueue(db, s)
        await run_job(db, eid)
        await showcase(db, "helpful", await inspect(db, eid, s["id"]))
    msg = Message()
    update = SimpleNamespace(update_id=2001)
    await handle(msg, update)
    assert sent == [(WARNING, HOME)]
    await handle(msg, update)
    assert len(sent) == 1
    msg.text = "/demo"
    for page in range(5):
        await handle(msg, SimpleNamespace(update_id=2002 + page))
        assert "Fixture" in sent[-1][0]
        msg.text = sent[-1][1][0]
    assert "5/8" in sent[-1][0] and "7/8" in sent[-1][0]
    msg.chat.type = "group"
    await handle(msg, SimpleNamespace(update_id=2010))
    assert len(sent) == 6


async def test_repeat_call_stops():
    class Loop(Fixture):
        def respond(self, role, p):
            return dict(name="get_payment_options", arguments=dict(purpose="rental", channel="qr"))

    async with connect() as db:
        s = await db.scope(uid())
        result = await run_job(db, await enqueue(db, s), Loop())
        assert result["reason"] == "tool_loop" and result["usage"]["calls"] == 2
        assert result["decision"] == "insufficient"


async def test_no_failure_keeps_version():
    class Success(Fixture):
        def respond(self, role, p):
            if role == "analyze":
                return dict(task_success="success", failures=[])
            return super().respond(role, p)

    async with connect() as db:
        s = await db.scope(uid())
        r = await run_job(db, await enqueue(db, s), Success())
        assert r["decision"] == "no_change" and r["active"] == s["active"]
