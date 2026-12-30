"""HTTP contract tests against a loopback server. No paid models or telemetry."""

import asyncio
import json
from contextlib import asynccontextmanager

import pytest

from afterhours.contracts import Invalid, uid
from afterhours.db import connect
from afterhours.experiment import enqueue, run_job
from afterhours.fixture import Fixture
from afterhours.meta_fixture import MetaFixture
from afterhours.privacy import owner
from afterhours.provider import Live, Meter, authorized, profile


@pytest.fixture
def paid(monkeypatch):
    for key, value in {
        "LIVE_CLI": "1",
        "LIVE_DREAM": "1",
        "LIVE_CHAT": "1",
        "OPENAI_API_KEY": "local-test",
        "API_STYLE": "chat",
        "JUDGE_API_KEY": "",
        "MODEL_SEED": "",
        "MODEL_TEMPERATURE": "",
        "CYCLE_CALLS": "300",
        "CYCLE_SECONDS": "900",
        "SUPPORT_MODEL": "test-support",
        "JUDGE_MODEL": "test-judge",
        "SIMULATOR_MODEL": "test-sim",
        "REFLECTOR_MODEL": "test-reflect",
        "OWNER_SECRET": "local-test-only",
        "TELEGRAM_ALLOWLIST": "101,102",
        "JUDGE_BASE_URL": "",
        "LANGFUSE_PUBLIC_KEY": "",
        "CONTEXT_TOKENS": "4096",
        "OUTPUT_TOKENS": "700",
        "CHAT_TOKENS": "20000",
        "CYCLE_TOKENS": "200000",
        "CHAT_USD": "2",
        "CYCLE_USD": "2",
        "DAILY_USD": "20",
        "COST_SOURCE": "tariff",
        "MODEL_PRICES": json.dumps(
            {
                "test-" + name: {"input": "1", "output": "3"}
                for name in ["support", "judge", "sim", "reflect"]
            }
        ),
    }.items():
        monkeypatch.setenv(key, value)


@asynccontextmanager
async def server(monkeypatch, status=200, malformed=False):
    requests = []

    async def handle(reader, writer):
        headers = await reader.readuntil(b"\r\n\r\n")
        length = int(headers.lower().split(b"content-length: ")[1].split(b"\r")[0])
        p = json.loads(await reader.readexactly(length))
        role = p["response_format"]["json_schema"]["name"]
        requests.append(p)
        msg = {"role": "assistant", "content": None}
        if p.get("tool_choice"):
            args = dict(arguments=dict(purpose="rental", channel="transfer"), facts={})
            msg["tool_calls"] = [
                dict(
                    type="function",
                    id="t",
                    function=dict(name="get_payment_options", arguments=json.dumps(args)),
                )
            ]
        else:
            payload = json.loads(p["messages"][1]["content"])
            if role == "support":
                data = dict(action="continue_rental", text="Доступен перевод.")
            elif role == "judge":
                verdict = dict(
                    result="fail",
                    action="continue_purchase",
                    critical=False,
                    violations=["assume_purchase"],
                    consistent=True,
                    evidence_event_ids=[2],
                )
                data = dict(first=verdict, second=verdict)
            else:
                data = Fixture().respond(role, payload)
            msg["content"] = json.dumps(data)
        if malformed:
            msg = {"role": "assistant", "content": "{!"}
        body = json.dumps(
            dict(
                id="test",
                model=p["model"],
                created=1,
                object="chat.completion",
                choices=[dict(index=0, message=msg, finish_reason="stop")],
                usage=dict(prompt_tokens=11, completion_tokens=3, total_tokens=14),
            )
        ).encode()
        writer.write(
            f"HTTP/1.1 {status} Test\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode()
            + body
        )
        await writer.drain()
        writer.close()

    async with await asyncio.start_server(handle, "127.0.0.1", 0) as srv:
        monkeypatch.setenv(
            "OPENAI_BASE_URL", f"http://127.0.0.1:{srv.sockets[0].getsockname()[1]}/v1"
        )
        yield requests


async def test_live_contract(paid, monkeypatch):
    async with connect() as db, server(monkeypatch) as requests:
        s = await db.scope("cli", "live")
        job = await enqueue(db, s, probe=True)
        report = await run_job(db, job)
        assert report["reason"] == "probe_ok"
        assert report["usage"]["tokens"] == 84
        assert set(r["model"] for r in requests) == {
            "test-support",
            "test-sim",
            "test-judge",
            "test-reflect",
        }
        assert len(requests) == 6
        assert authorized(owner(101), False) and not authorized(owner(103), False)
        assert not profile(True)["self_judge"]
        monkeypatch.setenv("JUDGE_MODEL", "test-reflect")
        assert profile(True)["self_judge"]


@pytest.mark.parametrize("status,bad,count", [(429, False, 1), (200, True, 2)])
async def test_failed_live(paid, monkeypatch, status, bad, count):
    async with connect() as db, server(monkeypatch, status, bad) as requests:
        s = await db.scope("cli", "live")
        report = await run_job(db, await enqueue(db, s, probe=True))
        assert report["decision"] == "insufficient"
        assert len(requests) == count
        assert report["active"] == s["active"]


@pytest.mark.parametrize(
    "limit", ["CHAT_USD", "CYCLE_USD", "DAILY_USD", "CHAT_TOKENS", "CYCLE_TOKENS"]
)
async def test_reservation(paid, monkeypatch, limit):
    async with connect() as db, server(monkeypatch) as requests:
        monkeypatch.setenv(limit, "0.000001" if limit.endswith("USD") else "1")
        s = await db.scope("cli", "live")
        config = profile(True)
        chat = limit.startswith("CHAT")
        run = uid() if chat else await enqueue(db, s, probe=True)
        m = Meter(db, Live(config), config, run, s["id"], chat)
        with pytest.raises(Invalid, match="budget_limit"):
            await m.ask("judge", {})
        assert not requests
        if not chat:
            await db.execute("UPDATE experiments SET decision='cancelled' WHERE id=%s", run)


@asynccontextmanager
async def responses_server(monkeypatch):
    """Script only the wire provider. All graph, evaluator and SQL logic runs unchanged."""
    requests = []
    annotations = {}

    async def handle(reader, writer):
        head = await reader.readuntil(b"\r\n\r\n")
        path = head.split()[1].decode()
        if path.startswith("/v1/models/"):
            obj = dict(id=path.split("/")[-1], object="model", owned_by="mock", created=1)
        else:
            length = int(head.lower().split(b"content-length: ")[1].split(b"\r")[0])
            p = json.loads(await reader.readexactly(length))
            role = p["text"]["format"]["name"]
            payload = json.loads(p["input"])
            requests.append((path, role, payload, p))
            if path == "/v1/responses/input_tokens":
                obj = dict(object="response.input_tokens", input_tokens=120)
            else:
                if payload.get("probe"):
                    data = {
                        "name": "get_payment_options",
                        "arguments": {"purpose": "rental", "channel": "transfer"},
                        "facts": {},
                    }
                elif role == "judge" and "semantic_required" not in payload["rubric"]:
                    verdict = dict(
                        result="fail",
                        action="continue_purchase",
                        critical=False,
                        violations=["assume_purchase"],
                        consistent=True,
                        evidence_event_ids=[2],
                    )
                    data = dict(first=verdict, second=verdict)
                elif (
                    role == "support"
                    and payload["events"][0]["text"] == "Доступен ли перевод для аренды?"
                ):
                    data = dict(action="continue_rental", text="Доступен перевод.")
                else:
                    sim = json.loads(p["input"])
                    for field in ["events", "first", "second"]:
                        for event in sim.get(field, []):
                            if event["kind"] == "assistant":
                                event["action"] = annotations.get(event["text"], "other")
                    data = MetaFixture().respond(role, sim)
                if "name" in data:
                    item = dict(
                        type="function_call",
                        name=data.pop("name"),
                        call_id="c",
                        arguments=json.dumps(data),
                    )
                else:
                    if role == "support":
                        annotations[data["text"]] = data["action"]
                    item = dict(
                        type="message",
                        id="m",
                        role="assistant",
                        status="completed",
                        content=[dict(type="output_text", text=json.dumps(data), annotations=[])],
                    )
                obj = dict(
                    id="r",
                    created_at=123,
                    model=p["model"],
                    object="response",
                    output=[item],
                    status="completed",
                    usage=dict(
                        input_tokens=120,
                        input_tokens_details=dict(cached_tokens=0, cache_write_tokens=0),
                        output_tokens=10,
                        output_tokens_details=dict(reasoning_tokens=2),
                        total_tokens=130,
                    ),
                )
        body = json.dumps(obj).encode()
        writer.write(
            f"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode()
            + body
        )
        await writer.drain()
        writer.close()

    async with await asyncio.start_server(handle, "127.0.0.1", 0) as srv:
        monkeypatch.setenv(
            "OPENAI_BASE_URL", f"http://127.0.0.1:{srv.sockets[0].getsockname()[1]}/v1"
        )
        monkeypatch.setenv("API_STYLE", "responses")
        yield requests


async def test_responses_cycle_no_leaks(paid, monkeypatch):
    from afterhours.contracts import corpus
    from afterhours.fixture import ASSUMPTIONS
    from afterhours.fresh import seal

    async with connect() as db, responses_server(monkeypatch) as calls:
        assert len(await Live(profile(True)).availability()) == 4
        s = await db.scope("cli", "live")
        probe = await run_job(db, await enqueue(db, s, probe=True))
        assert probe["reason"] == "probe_ok"
        private = []
        for i in range(8):
            text = f"Закрытый пример номер {i} — взнос за апартаменты."
            monkeypatch.setitem(ASSUMPTIONS, text, "rental")
            private.append(
                corpus()[0].model_copy(
                    update=dict(
                        id=uid(),
                        group_id=uid(),
                        opening_message=text,
                        split="fresh",
                        origin="synthetic",
                    )
                )
            )
        await seal(db, private)
        eid = await enqueue(db, s)
        report = await run_job(db, eid)
        assert report["decision"] == "promote", report
        assert report["metrics"]["wins"] == 8
        assert report["usage"]["tokens"] == report["usage"]["calls"] * 130
        assert len(calls) == 2 * (report["usage"]["calls"] + 6)
        for idx in range(0, len(calls), 2):
            count, gen = calls[idx : idx + 2]
            assert gen[0] == "/v1/responses"
            assert all(gen[3][key] == v for key, v in count[3].items())
            assert gen[3]["store"] is False and gen[3]["service_tier"] == "default"
            assert '"default":' not in json.dumps(count[3])
            if gen[1] == "reflect":
                assert "Закрытый пример" not in str(gen[2])
            if gen[1] == "support":
                assert not {
                    "split",
                    "group_id",
                    "hidden_facts",
                    "required",
                    "forbidden",
                }.intersection(gen[2])
            if gen[1] == "judge":
                assert "action" not in str(gen[2]["first"]) and "candidate" not in str(gen[2])
        assert len([r for r in calls if r[1] == "reflect"]) == 4


def test_langfuse_failure(monkeypatch):
    import langfuse

    from afterhours.provider import telemetry

    def offline():
        raise ConnectionError

    for key in ("BASE_URL", "SECRET_KEY", "PUBLIC_KEY"):
        monkeypatch.setenv("LANGFUSE_" + key, "test")
    monkeypatch.setattr(langfuse, "get_client", offline)
    telemetry(uid(), uid(), "decision", {"decision": "reject"})


async def test_capture_telemetry(paid, monkeypatch):
    from afterhours.agent import session, turn

    captured = []
    for module in ("provider", "agent"):
        monkeypatch.setattr(
            "afterhours." + module + ".telemetry", lambda *args: captured.append(args)
        )
    async with connect() as db, responses_server(monkeypatch) as calls:
        s = await db.scope("cli", "live")
        tid = await session(db, s["id"], s["active"], "chat")
        cfg = profile(True)
        m = Meter(db, Live(cfg), cfg, tid, s["id"], True)
        await turn(m, tid, s["active"], "Платёж sk-proj-abcdef1234 support@example.test")
        assert captured
        assert "support@example.test" not in str(captured) + str(calls)
        assert "sk-proj-abcdef1234" not in str(captured) + str(calls)
        assert "[EMAIL_1]" in str(calls) and "[EMAIL_1]" not in str(captured)


async def test_meta_responses_end_to_end(paid, monkeypatch):
    from decimal import Decimal

    from afterhours.contracts import corpus
    from afterhours.fixture import ASSUMPTIONS
    from afterhours.meta import prepare, run_round, study_report
    from afterhours.meta_benchmark import seal_pair

    def panel(label):
        cases = []
        for i in range(8):
            # Random numeric runs in UUIDs can legitimately trigger PII masking.
            message = f"Private {label} {i} — взнос за апартаменты."
            monkeypatch.setitem(ASSUMPTIONS, message, "rental")
            cases.append(
                corpus()[0].model_copy(
                    update=dict(
                        id=uid(),
                        group_id=uid(),
                        opening_message=message,
                        split="fresh",
                        origin="synthetic",
                    )
                )
            )
        return cases

    async with connect() as db, responses_server(monkeypatch) as calls:
        # Earlier protocol tests may already have published the only scripted repair.
        await db.reset((await db.scope("cli", "live"))["id"], "cli")
        scope = await db.scope("cli", "live")
        with pytest.raises(Invalid, match="meta_preflight_required"):
            await prepare(db, scope)
        monkeypatch.setenv("JUDGE_MODEL", "test-reflect")
        with pytest.raises(Invalid, match="independent_judge_required"):
            await prepare(db, scope)
        monkeypatch.setenv("JUDGE_MODEL", "test-judge")
        check = await run_job(
            db, await enqueue(db, scope, probe=True, manual=True, meta_probe=True)
        )
        assert check["reason"] == "probe_ok" and check["usage"]["calls"] == 7
        left, right = panel("left"), panel("right")
        await seal_pair(db, left, right)
        with pytest.raises(Invalid, match="spent_group"):
            await seal_pair(db, panel("other"), right)
        assert not await db.one("SELECT id FROM panels WHERE experiment IS NULL")
        eid = await prepare(db, scope)
        r = await run_round(db, eid)
        assert r["decision"] == "no_change" and r["complete"], r
        assert r["paired"]["delta"] == "0" and r["paired"]["before"] == 8
        with pytest.raises(Invalid, match="meta_panel_required"):
            await prepare(db, scope)
        log = (await study_report(db, scope["id"]))["rounds"][0]
        assert set(log["manifest"]["selection"]).isdisjoint(log["manifest"]["holdout"])
        assert r["ledger"]["total"]["tokens"] == str(130 * len(log["calls"]))
        assert Decimal(r["ledger"]["total"]["usd"]) == Decimal("0.00015") * len(log["calls"])
        assert Decimal(r["ledger"]["meta_overhead"]["usd"]) > 0
        assert Decimal(r["ledger"]["fixed"]["usd"]) + Decimal(
            r["ledger"]["adaptive"]["usd"]
        ) == Decimal(r["ledger"]["total"]["usd"])
        assert len(calls) == 2 * (len(log["calls"]) + 7)
        for _, role, p, params in calls:
            if role in ("analyze", "reflect"):
                assert "Private" not in str(p)
            if role == "reflect":
                fields = params["text"]["format"]["schema"]["properties"]
                assert ("strategy" in fields) == (p.get("target") == "self")
            if role == "judge":
                assert "strategy" not in str(p) and "challenger" not in str(p)
        assert (
            len(
                [
                    p
                    for path, role, p, _ in calls
                    if path == "/v1/responses" and p.get("target") == "self"
                ]
            )
            == 2
        )


@pytest.mark.parametrize(("limit", "value"), [("CYCLE_USD", "0.004"), ("CYCLE_TOKENS", "1600")])
@pytest.mark.parametrize("stage", ["fixed", "adaptive", "mutation", "challenger"])
async def test_matched_caps_are_atomic(paid, monkeypatch, limit, value, stage):
    from afterhours.meta_metrics import MetaMeter

    monkeypatch.setenv(limit, value)
    async with connect() as db, responses_server(monkeypatch) as calls:
        scope = await db.scope("cli", "live")
        cfg = profile(True)
        eid = await enqueue(db, scope, probe=True, manual=True)
        meter = MetaMeter(db, Live(cfg), cfg, eid, scope["id"])
        meter.stage = stage
        # At mock tariffs, 832 tokens and $0.002232 fit the full cap but exceed a half.
        with pytest.raises(Invalid, match="matched_budget_exhausted"):
            await meter.reserve("reflect", 120)
        assert not await db.one("SELECT id FROM calls WHERE run=%s", eid)
        assert not calls
        await db.execute("UPDATE experiments SET decision='cancelled' WHERE id=%s", eid)


async def test_forecast_ignores_running_experiments(paid):
    from afterhours.budget import forecast

    pending = "SELECT count(*) n FROM experiments WHERE decision IS NULL"
    async with connect() as db, connect() as other:
        before = (await db.one(pending))["n"]
        async with other.slot("dream", 1) as running:
            assert running and (await forecast(db))["calls"]
        async with other.slot("forecast", 1) as taken:
            with pytest.raises(Invalid, match="busy"):
                assert taken and await forecast(db)
        assert (await db.one(pending))["n"] == before
