"""Exercise the mixed protocol against a loopback Responses endpoint."""

import asyncio
import json
import os

import pytest
from test_live import paid, responses_server  # noqa: F401

from afterhours import qwen
from afterhours.contracts import Invalid
from afterhours.db import connect
from afterhours.experiment import enqueue, run_job
from afterhours.improver import Strategy
from afterhours.meta_benchmark import Benchmark
from afterhours.meta_cost import ProbeProjection
from afterhours.meta_fixture import transfer_fixture
from afterhours.meta_metrics import MetaMeter
from afterhours.pilot import examples, request_for
from afterhours.provider import Live, profile


def setup_profile(monkeypatch):
    for key, val in dict(
        AFTERHOURS_HYBRID="1",
        API_STYLE="responses",
        OPENAI_BASE_URL="https://api.openai.com/v1",
        QWEN_MODEL=qwen.MODEL,
        QWEN_OUTPUT_TOKENS="640",
        CONTEXT_TOKENS="32768",
        CYCLE_TOKENS="2000000",
    ).items():
        monkeypatch.setenv(key, val)


def test_route_and_tool_schema(paid, monkeypatch):  # noqa: F811
    setup_profile(monkeypatch)
    cfg = profile(True)
    live = Live(cfg)
    assert cfg["models"]["judge"] == "test-judge"
    for role in ("support", "simulator", "analyze", "reflect"):
        assert cfg["models"][role] == qwen.MODEL
        with pytest.raises(Invalid, match="cloud_fallback_forbidden"):
            live.client(role)
    p = request_for(examples()[0], "baseline")
    a = live.params("support", p)
    assert "response_format" not in a and a["tool_choice"] == "required"
    assert a["max_completion_tokens"] == 640
    assert a["tools"][-1]["function"]["name"] == "reply_to_customer"
    assert len(a["tools"]) == 1
    assert len(live.params("support", dict(p, reply_only=False))["tools"]) > 1
    assert live.params("judge", {})["model"] == "test-judge"
    monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1:1888")
    with pytest.raises(Invalid, match="invalid_hybrid_profile"):
        profile(True)


@pytest.mark.parametrize("real", [False, True])
async def test_pilot(paid, monkeypatch, real):  # noqa: F811
    if real and not os.getenv("QWEN_SESSION"):
        pytest.skip("requires a local Qwen launcher")
    async with connect() as db, responses_server(monkeypatch) as calls:
        loopback = os.environ["OPENAI_BASE_URL"]
        setup_profile(monkeypatch)
        original = Live.client

        def client(self, role):
            assert role == "judge"
            with monkeypatch.context() as patch:
                patch.setenv("OPENAI_BASE_URL", loopback)
                return original(self, role)

        monkeypatch.setattr(Live, "client", client)
        cfg = profile(True)
        if not real:
            projection = ProbeProjection(cfg, False)

            def fake_request(params):
                role = (
                    "support"
                    if "tools" in params
                    else params["response_format"]["json_schema"]["name"]
                )
                p = json.loads(params["messages"][1]["content"])
                if (
                    role == "support"
                    and not p.get("probe")
                    and p["events"][0]["text"] != "Доступен ли перевод для аренды?"
                ):
                    data = super(ProbeProjection, projection).respond(role, p)
                else:
                    data = projection.respond(role, p)
                return data, dict(prompt_tokens=100, completion_tokens=50, total_tokens=150)

            monkeypatch.setattr(qwen, "request", fake_request)
            monkeypatch.setattr(qwen, "inputs", lambda _: 100)
            monkeypatch.setattr(qwen, "available", lambda: None)
        assert set(await Live(cfg).availability()) == {"test-judge", qwen.MODEL}
        s = await db.scope("cli", "live")
        check = await run_job(db, await enqueue(db, s, manual=True, probe=True, meta_probe=True))
        assert check["reason"] == "probe_ok", check
        assert len(calls) == 2
        eid = await enqueue(db, s, manual=True, probe=True, pilot_run=True)
        r = await run_job(db, eid)
        assert r["reason"] == "pilot_ok", r
        assert r["decision"] == "no_change" and r["active"] == s["active"]
        assert not await db.one("SELECT id FROM meta_panels WHERE experiment=%s", eid)
        assert len(r["pilot"]) == 2 and len(calls) == 10
        assert all(role == "judge" for _, role, _, _ in calls)
        assert all("lessons" not in str(p) and "strategy" not in str(p) for _, _, p, _ in calls)
        for i in (2, 6):
            assert calls[i][2]["first"] == calls[i + 2][2]["second"]
        assert {item["model"] for item in r["role_usage"]} == {qwen.MODEL, "test-judge"}
        assert r["usage"]["pending"] == 0
        print("Offline rehearsal", check["role_usage"], r["role_usage"])


@pytest.mark.parametrize("slots", [1, 4])
async def test_transfer_order_and_isolation(monkeypatch, slots):
    cases = transfer_fixture()
    active = set()
    peak = 0

    async def check(self, arm, stage, case, version):
        nonlocal peak
        assert self.db not in active
        active.add(self.db)
        peak = max(peak, len(active))
        await asyncio.sleep(0)
        active.remove(self.db)
        self.reference[case.id] = True
        return {"checks": {"candidate": {"pass": cases.index(case) % 2 == 0}}}

    monkeypatch.setattr(Benchmark, "check", check)
    async with connect() as db:
        cfg = dict(hybrid=True, concurrency=slots)
        meter = MetaMeter(db, Live(cfg), cfg, "test", "test")
        snapshot = Strategy().snapshot()
        job = dict(baseline="base", manifest=dict(fixed=snapshot, incumbent=snapshot))
        bench = Benchmark(meter, job, [], cases)
        assert await bench.transfer("fixed", dict(deployed="base")) == [
            i % 2 == 0 for i in range(len(cases))
        ]
        assert len(bench.reference) == len(cases)
        assert peak == min(2, slots)
