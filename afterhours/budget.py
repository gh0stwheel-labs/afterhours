"""Price a scripted workload locally. These numbers never enter the billing ledger."""

from __future__ import annotations

import asyncio
from collections import Counter
from decimal import Decimal

from .contracts import Data, Invalid, Role, uid
from .db import DB
from .experiment import enqueue, run_job
from .fixture import Fixture
from .provider import Live, estimate_tokens, price, profile


class Forecast(Fixture):
    def __init__(self, settings: Data):
        super().__init__()
        self.adapter = Live(settings)
        self.stats: dict[str, Counter[str]] = {}

    async def request(self, role: Role, payload: Data) -> tuple[Data, Data]:
        body = self.respond(role, payload)
        params = self.adapter.params(role, payload)
        counts = self.stats.setdefault(role, Counter())
        counts["calls"] += 1
        counts["input"] += await asyncio.to_thread(estimate_tokens, params)
        counts["output"] += await asyncio.to_thread(estimate_tokens, body)
        return body, {}


async def forecast(db: DB, *, pilot_run: bool = False) -> Data:
    cfg = profile(True, require_key=False)
    provider = Forecast(cfg)
    scope = await db.scope(uid())
    job = await enqueue(db, scope, manual=True, probe=pilot_run, pilot_run=pilot_run)
    report = await run_job(db, job, provider, slot="forecast")
    if report.get("decision") == "busy":
        await db.execute("DELETE FROM scopes WHERE id=%s", scope["id"])
        raise Invalid("busy")
    expected = ("reason", "pilot_ok") if pilot_run else ("decision", "promote")
    if report.get(expected[0]) != expected[1]:
        raise Invalid("forecast_incomplete")
    total = Decimal(0)
    scenario = Decimal(0)
    for role, counts in provider.stats.items():
        model = cfg["models"][role]
        total += price(cfg, model, counts["input"], counts["output"])
        scenario += price(cfg, model, counts["input"], counts["calls"] * cfg["OUTPUT_TOKENS"])
    return dict(
        source="estimate from scripted fixture, not measured Live usage",
        roles=provider.stats,
        estimated_usd=str(total),
        same_inputs_max_outputs_usd=str(scenario),
        model_ids=cfg["models"],
        limit_usd=cfg["CYCLE_USD"],
        limit_tokens=cfg["CYCLE_TOKENS"],
        daily_usd=cfg["DAILY_USD"],
        calls=sum(x["calls"] for x in provider.stats.values()),
    )
