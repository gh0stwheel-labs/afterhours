"""A public first-decision diagnostic. It never consumes a panel or releases a policy."""

from __future__ import annotations

import asyncio
import time

from psycopg.types.json import Jsonb

from . import qwen
from .agent import confirm, event, initial
from .contracts import CARDS, Case, Data, Invalid, Reply, corpus
from .evaluation import compare
from .fixture import HELPFUL
from .provider import Live, Meter, decode, profile


def examples() -> list[Case]:
    cases = [c for c in corpus() if c.id in ("E01", "R01")]
    if len(cases) != 2:
        raise Invalid("pilot_cases_missing")
    return cases


def order(case: Case) -> tuple[str, str]:
    return ("baseline", "candidate") if case.id == "E01" else ("candidate", "baseline")


def request_for(case: Case, arm: str) -> Data:
    s = initial("pilot", "baseline")
    return dict(
        reply_only=True,
        events=[dict(kind="customer", id=1, step=1, text=case.opening_message)],
        knowledge=CARDS,
        lessons=[] if arm == "baseline" else [HELPFUL.render()],
        confirmed_facts={},
        procedure="unknown",
        environment=s["environment"],
    )


def observation(case: Case, reply: Reply) -> Data:
    s = initial("pilot", "baseline")
    s["step"] = 1
    event(s, "customer", text=case.opening_message)
    confirm(s, reply.facts)
    event(s, "assistant", text=reply.text, action=reply.action, sources=reply.sources)
    return dict(events=s["events"], environment=s["environment"], step=1)


async def local_check() -> Data:
    cfg = profile(True, require_key=False)
    if not cfg.get("hybrid"):
        raise Invalid("local_launcher_required")
    await asyncio.to_thread(qwen.available)
    client = Live(cfg)
    rows = []
    for case in examples():
        for arm in order(case):
            payload = request_for(case, arm)
            start = time.monotonic_ns()
            count = await client.inputs("support", payload)
            if count + cfg["local_output"] > cfg["CONTEXT_TOKENS"]:
                raise Invalid("context_limit")
            body, usage = await client.request("support", payload)
            reply = decode("support", body)
            if not isinstance(reply, Reply):
                raise Invalid("pilot_expected_text")
            observation(case, reply)
            rows.append(
                dict(
                    case=case.id,
                    arm=arm,
                    text=reply.text,
                    elapsed_ns=time.monotonic_ns() - start,
                    counted=count,
                    reported=usage["prompt_tokens"],
                    output=usage["completion_tokens"],
                )
            )
    return dict(mode="local_only", rows=rows)


async def pilot(m: Meter) -> None:
    for case in examples():
        prior = await m.db.one(
            "SELECT checks FROM pairs WHERE experiment=%s AND case_id=%s", m.run, case.id
        )
        if prior:
            if prior["checks"]["invalid"]:
                raise Invalid("invalid_comparison")
            continue
        trials: dict[str, Data] = {}
        for arm in order(case):
            m.steps = 0
            reply = await m.ask("support", request_for(case, arm))
            if not isinstance(reply, Reply):
                raise Invalid("pilot_expected_text")
            trials[arm] = observation(case, reply)
        checks = await compare(m, case, trials["baseline"], trials["candidate"], True)
        checks["public_trials"] = trials
        await m.db.execute(
            "INSERT INTO pairs VALUES(%s,%s,%s,%s,%s)",
            m.run,
            case.id,
            "pilot",
            case.group_id,
            Jsonb(checks),
        )
        if checks["invalid"]:
            raise Invalid("invalid_comparison")
