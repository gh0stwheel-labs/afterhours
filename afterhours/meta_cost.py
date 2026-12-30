"""Reprice observed sandbox request shapes without consuming holdouts or contacting a model."""

from __future__ import annotations

import asyncio
from decimal import Decimal

from .contracts import Data, Invalid, Role, uid
from .db import DB
from .experiment import enqueue, run_job
from .meta import prepare, run_round
from .meta_fixture import MetaFixture
from .provider import Live, estimate_tokens, price, profile


class Projection(MetaFixture):
    def __init__(self, cfg: Data, repair: bool, distinct: bool = False):
        super().__init__(repair)
        self.distinct = distinct
        self.live = Live(cfg)
        self.samples: list[tuple[Role, int, int]] = []

    async def request(self, role: Role, payload: Data) -> tuple[Data, Data]:
        answer = self.respond(role, payload)
        if self.distinct and payload.get("target") == "support" and payload["strategy"]["memory"]:
            answer["rule"]["guard"] = "before_draft"
        params = self.live.params(role, payload)
        self.samples.append(
            (
                role,
                await asyncio.to_thread(estimate_tokens, params),
                await asyncio.to_thread(estimate_tokens, answer),
            )
        )
        return answer, {}


class ProbeProjection(Projection):
    def respond(self, role: Role, p: Data) -> Data:
        if p.get("probe"):
            return dict(
                name="get_payment_options",
                arguments=dict(purpose="rental", channel="transfer"),
                facts={},
            )
        if role == "support":
            return dict(action="continue_rental", text="Доступен перевод.")
        if role == "analyze":
            return dict(task_success="unknown", failures=[])
        if role == "judge":
            failed = dict(
                result="fail",
                action="continue_purchase",
                critical=False,
                violations=["assume_purchase"],
                consistent=True,
                evidence_event_ids=[2],
            )
            return dict(first=failed, second=failed)
        return super().respond(role, p)


async def probe_forecast(db: DB, cfg: Data) -> Data:
    probe = ProbeProjection(cfg, False)
    eid = await enqueue(db, await db.scope(uid()), probe=True, manual=True, meta_probe=True)
    if (await run_job(db, eid, probe)).get("reason") != "probe_ok":
        raise Invalid("projection_probe_incomplete")
    setup = sum((price(cfg, cfg["models"][role], i, o) for role, i, o in probe.samples), Decimal(0))
    return dict(calls=len(probe.samples), estimated_usd=str(setup))


async def meta_forecast(db: DB, rounds: int) -> Data:
    if rounds < 1:
        raise Invalid("invalid_horizon")
    cfg = profile(True, require_key=False)
    probe_costs = await probe_forecast(db, cfg)
    setup = Decimal(probe_costs["estimated_usd"])
    scenarios: Data = {}
    for scenario in ("neutral", "repair", "distinct"):
        repair = scenario == "repair"
        scope = await db.scope(uid())
        estimates: list[Data] = []
        for _ in range(rounds):
            adapter = Projection(cfg, repair, scenario == "distinct")
            eid = await prepare(db, scope, repair)
            outcome = await run_round(db, eid, adapter)
            calls = await db.all(
                "SELECT research_stage stage,role FROM calls WHERE run=%s ORDER BY created,id", eid
            )
            costs = {
                key: Decimal(0)
                for key in (
                    "estimated_usd",
                    "fixed_usd",
                    "adaptive_usd",
                    "meta_usd",
                    "same_inputs_max_outputs_usd",
                )
            }
            inputs = outputs = 0
            for call, (role, nin, nout) in zip(calls, adapter.samples, strict=True):
                if call["role"] != role:
                    raise Invalid("projection_call_mismatch")
                model = cfg["models"][role]
                inputs += nin
                outputs += nout
                amount = price(cfg, model, nin, nout)
                costs["estimated_usd"] += amount
                costs["same_inputs_max_outputs_usd"] += price(cfg, model, nin, cfg["OUTPUT_TOKENS"])
                if call["stage"] == "shared":
                    costs["fixed_usd"] += amount / 2
                    costs["adaptive_usd"] += amount / 2
                elif call["stage"] == "fixed":
                    costs["fixed_usd"] += amount
                else:
                    costs["adaptive_usd"] += amount
                    if call["stage"] in ("mutation", "challenger"):
                        costs["meta_usd"] += amount
            estimates.append(
                dict(
                    complete=outcome["complete"],
                    stop=outcome.get("error"),
                    allocation={
                        arm: outcome["ledger"][arm]["calls"]
                        for arm in ("fixed", "adaptive", "meta_overhead")
                    },
                    calls=len(calls),
                    judge_calls=sum(role == "judge" for role, _, _ in adapter.samples),
                    local_calls=sum(adapter.live.local(role) for role, _, _ in adapter.samples),
                    inputs=inputs,
                    outputs=outputs,
                    **{k: str(v) for k, v in costs.items()},
                )
            )
            if not outcome["complete"]:
                break
        scenarios[scenario] = dict(
            complete=len(estimates) == rounds and all(it["complete"] for it in estimates),
            iterations=estimates,
            including_one_preflight_usd=str(
                setup + sum(Decimal(x["estimated_usd"]) for x in estimates)
            ),
            calls=sum(x["calls"] for x in estimates),
            **{k: str(sum(Decimal(x[k]) for x in estimates)) for k in costs},
        )
    return dict(
        source="Estimates from scripted request shapes and uncached rates. No paid usage. One preflight itemized separately. Incomplete scenarios price only attempted calls.",
        preflight=probe_costs,
        scenarios=scenarios,
        rounds=rounds,
        required_fresh_groups=16 * rounds,
        prices=cfg["prices"],
        models=cfg["models"],
        per_round_limits=dict(calls=cfg["calls"], tokens=cfg["CYCLE_TOKENS"], usd=cfg["CYCLE_USD"]),
        daily_usd=cfg["DAILY_USD"],
        sum_of_round_caps_usd=str(Decimal(cfg["CYCLE_USD"]) * rounds),
    )
