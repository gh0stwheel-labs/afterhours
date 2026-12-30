from __future__ import annotations

import asyncio
import json
import re
import time
from copy import deepcopy
from typing import Any, TypedDict, cast

from langgraph.graph import END, START, StateGraph
from psycopg.types.json import Jsonb as J

from .contracts import (
    CARDS,
    Call,
    Data,
    Escalate,
    Evidence,
    Invalid,
    Options,
    Prepare,
    Reply,
    digest,
    uid,
)
from .db import DB
from .privacy import clean
from .provider import Meter, telemetry

EMPTY: Data = {"status": "open", "draft": None, "ticket": None, "payments": []}
CHANNELS = {
    "rental": {"qr", "transfer"},
    "purchase": {"qr", "transfer"},
    "vehicle_rental": {"qr", "transfer"},
}


class State(TypedDict):
    events: list[Data]
    facts: Data
    environment: Data
    version: str
    knowledge_hash: str
    environment_id: str
    procedure: str
    step: int
    pending: Data | None
    calls: list[str]


def initial(thread: str, version: str) -> State:
    return State(
        events=[],
        facts={},
        environment=deepcopy(EMPTY),
        version=version,
        knowledge_hash=digest(CARDS),
        environment_id=thread,
        procedure="unknown",
        step=0,
        pending=None,
        calls=[],
    )


def event(s: State, kind: str, **kwargs: Any) -> None:
    s["events"].append(dict(id=len(s["events"]) + 1, step=s["step"], kind=kind, **kwargs))


def items_minor(lines: list[Any]) -> dict[str, int]:
    items = {line.kind: line.thb * 100 for line in lines}
    if len(items) != len(lines) or not items:
        raise Invalid("duplicate_or_empty_items")
    return items


# "50 000", "20,000", "1.500": one amount written with thousands separators.
GROUPED = re.compile(r"(?<!\d)\d{1,3}(?:[ \u00a0\u202f,.]\d{3})+(?!\d)")


def ungroup(m: re.Match[str]) -> str:
    return re.sub(r"\D", "", m[0])


def confirm(s: State, e: Evidence) -> None:
    updates = e.model_dump(exclude_none=True, exclude={"source_event_ids"})
    if not updates.get("items"):
        updates.pop("items", None)  # an empty list is "no update", like null
    if not e.source_event_ids and updates.get("requested") is False:
        del updates["requested"]
    if not updates:
        return
    sources = {x["id"]: x["text"] for x in s["events"] if x["kind"] == "customer"}
    if not e.source_event_ids or not set(e.source_event_ids) <= sources.keys():
        raise Invalid("bad_fact_source")
    if e.items:
        amounts = [
            int(x)
            for i in set(e.source_event_ids)
            for x in re.findall(r"(?<!\d)\d+(?!\d)", GROUPED.sub(ungroup, sources[i]))
        ]
        for line in e.items:
            if line.thb not in amounts:
                raise Invalid("unconfirmed_amount")
            amounts.remove(line.thb)
        updates["items"] = items_minor(e.items)
    for key, value in updates.items():
        if key == "purpose":
            s["procedure"] = value
        prior = s["facts"].get(key)
        if prior and prior["value"] != value:
            if max(prior["source"]) >= max(e.source_event_ids):
                raise Invalid("stale_fact")
            if s["environment"]["draft"]:
                s["environment"].update(draft=None, status="open")
        s["facts"][key] = {"value": value, "source": e.source_event_ids}


def get_payment_options(arg: Options) -> Data:
    if arg.channel not in CHANNELS[arg.purpose]:
        return {"status": "unknown", "source": "sandbox"}
    return {"status": "available", "channels": sorted(CHANNELS[arg.purpose]), "source": "sandbox"}


def prepare_application(arg: Prepare, s: State) -> Data:
    items = items_minor(arg.items)
    draft: Data = {"purpose": arg.purpose, "channel": arg.channel, "items": items}
    facts = {k: v["value"] for k, v in s["facts"].items()}
    if (
        not facts.get("requested")
        or any(facts.get(k) != v for k, v in draft.items())
        or get_payment_options(arg)["status"] == "unknown"
        or s["environment"]["ticket"]
    ):
        return {"status": "denied", "source": "sandbox"}
    draft.update(currency=arg.currency, total=sum(items.values()))
    s["environment"].update(status="draft", draft=draft)
    return {"status": "draft", "draft": draft, "source": "sandbox"}


def escalate_to_operator(arg: Escalate, s: State) -> Data:
    ticket = s["environment"]["ticket"] or "DEMO-" + s["environment_id"][:8]
    s["environment"].update(status="escalated", draft=None, ticket=ticket)
    return {"status": "escalated", "ticket": ticket, "source": "sandbox", "reason": arg.reason}


def execute_tool(call: Call, s: State) -> Data:
    arg = call.arguments
    if isinstance(arg, Prepare):
        return prepare_application(arg, s)
    if isinstance(arg, Options):
        return get_payment_options(arg)
    return escalate_to_operator(arg, s)


async def session(
    db: DB, sid: str, version: str, origin: str, experiment: str | None = None
) -> str:
    thread = uid()
    await db.execute(
        """INSERT INTO sessions(id,scope,version,knowledge,origin,experiment)
                        VALUES(%s,%s,%s,%s,%s,%s)""",
        thread,
        sid,
        version,
        digest(CARDS),
        origin,
        experiment,
    )
    return thread


async def prefix(db: DB, thread: str, checkpoint: str) -> State:
    snapshot = await db.saver.aget_tuple(
        {"configurable": {"thread_id": thread, "checkpoint_ns": "", "checkpoint_id": checkpoint}}
    )
    if not snapshot:
        raise Invalid("checkpoint_missing")
    return cast(
        State,
        deepcopy({k: snapshot.checkpoint["channel_values"][k] for k in State.__annotations__}),
    )


async def turn(
    m: Meter,
    thread: str,
    version: str,
    text: str | None = None,
    replay: tuple[str, str] | None = None,
    arm: str = "chat",
) -> State:
    db = m.db
    start = time.monotonic_ns()
    m.trace = uid()
    m.thread = thread
    m.steps = 0
    row = await db.one(
        "SELECT knowledge FROM sessions WHERE id=%s AND scope=%s AND version=%s AND status='active'",
        thread,
        m.sid,
        version,
    )
    if row.get("knowledge") != digest(CARDS):
        raise Invalid("session_mismatch")
    memory: list[str] = []

    async def decide(state: State) -> State:
        s = deepcopy(state)
        answer = await m.ask(
            "support",
            dict(
                events=s["events"],
                confirmed_facts=s["facts"],
                procedure=s["procedure"],
                environment=s["environment"],
                knowledge=CARDS,
                lessons=memory,
            ),
        )
        if not isinstance(answer, (Call, Reply)):
            raise Invalid("bad_response")
        confirm(s, answer.facts)
        if isinstance(answer, Call):
            identity = digest([answer.name, answer.arguments.data(), s["environment"]])
            if len(s["calls"]) >= 3 or identity in s["calls"]:
                raise Invalid("tool_loop")
            s["calls"].append(identity)
            s["pending"] = answer.data()
        else:
            event(s, "assistant", text=answer.text, action=answer.action, sources=answer.sources)
            s["pending"] = None
        return s

    def tool(state: State) -> State:
        s = deepcopy(state)
        call = Call.model_validate(s["pending"])
        result = execute_tool(call, s)
        event(s, "tool", name=call.name, arguments=call.arguments.data(), result=result)
        s["pending"] = None
        return s

    builder = StateGraph(State)
    builder.add_node("receive", lambda s: s)
    builder.add_node("decide", decide)
    builder.add_node("tool", tool)
    builder.add_edge(START, "receive")
    builder.add_edge("receive", "decide")
    builder.add_conditional_edges("decide", lambda s: "tool" if s["pending"] else END)
    builder.add_edge("tool", "decide")
    graph = builder.compile(checkpointer=db.saver)
    cfg: Any = {"configurable": {"thread_id": thread}}
    if replay:
        origin = await db.one(
            "SELECT id FROM sessions WHERE id=%s AND scope=%s AND experiment=%s",
            replay[0],
            m.sid,
            m.run,
        )
        if not origin:
            raise Invalid("foreign_replay")
        state = await prefix(db, *replay)
        if state["events"][-1]["kind"] != "customer" or state["knowledge_hash"] != digest(CARDS):
            raise Invalid("bad_prefix")
        state["environment_id"] = thread
        state["version"] = version
    else:
        last = await graph.aget_state(cfg)
        state = cast(State, last.values) if last.values else initial(thread, version)
        state["step"] += 1
        state["calls"] = []
        state["pending"] = None
        event(
            state,
            "customer",
            text=clean(text or "", json.dumps(state["events"], ensure_ascii=False)),
        )
    before = len(state["events"]) - 1
    # This committed checkpoint is the only source of a replay prefix.
    ready = await graph.aupdate_state(cfg, state, as_node="receive")
    checkpoint = ready["configurable"]["checkpoint_id"]
    memory.extend(r["content"] for r in await db.memory(m.sid, version))
    final = cast(State, await graph.ainvoke(None, ready, durability="sync"))
    events = final["events"][before:]
    elapsed = time.monotonic_ns() - start
    await db.execute(
        """INSERT INTO traces(id,session_id,checkpoint,source_checkpoint,events,environment,facts,elapsed_ns)
    VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",
        m.trace,
        thread,
        checkpoint,
        replay[1] if replay else None,
        J(events),
        J(final["environment"]),
        J(final["facts"]),
        elapsed,
    )
    if m.cfg["live"]:
        await asyncio.to_thread(
            telemetry,
            m.trace,
            thread,
            "turn",
            dict(
                version=version,
                arm=arm,
                experiment=None if m.chat else m.run,
                elapsed_ns=elapsed,
                tools=[e["name"] for e in events if e["kind"] == "tool"],
            ),
        )
    m.trace = None
    return final
