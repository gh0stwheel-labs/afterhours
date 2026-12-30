"""One candidate, a precommitted paired design and a transactional release decision."""

from __future__ import annotations

import asyncio
import time
from typing import cast

from psycopg.types.json import Jsonb as J

from .agent import EMPTY, session, turn
from .contracts import (
    CARDS,
    PROMPTS,
    ROOT,
    Call,
    Case,
    Data,
    Disclosure,
    Invalid,
    Proposal,
    corpus,
    digest,
    uid,
)
from .db import DB
from .evaluation import Gate, aggregate, compare, group_cases, objective, observed
from .fixture import Fixture
from .fresh import consume
from .improver import Improver, Strategy
from .pilot import pilot
from .provider import Live, Meter, Provider, authorized, profile, telemetry


def manifest(live: bool, harmful: bool = False) -> Data:
    files = sorted((ROOT / "afterhours").glob("*.py")) + [ROOT / "uv.lock"]
    cases = [c for c in corpus() if not live or c.split != "fixture_eval"]
    return dict(
        code=digest({p.name: p.read_text() for p in files}),
        knowledge={k: digest(v) for k, v in CARDS.items()},
        prompts={k: digest(v) for k, v in PROMPTS.items()},
        config=profile(live),
        public={c.id: digest(c.data()) for c in cases},
        initial=EMPTY,
        thresholds=dict(min_groups=8, min_wins=2, max_losses=0, min_delta="1/10"),
        harmful=harmful,
        source="live" if live else "fixture",
        max_turns=4,
    )


async def enqueue(
    db: DB,
    scope: Data,
    harmful: bool = False,
    probe: bool = False,
    manual: bool = False,
    *,
    meta_probe: bool = False,
    pilot_run: bool = False,
) -> str:
    live = scope["mode"] == "live"
    if meta_probe and (not probe or live and scope["owner"] != "cli"):
        raise Invalid("invalid_probe")
    if live and (harmful or not authorized(scope["owner"], False)):
        raise Invalid("paid_disabled")
    plan = manifest(live, harmful)
    if pilot_run and (
        not probe
        or meta_probe
        or not manual
        or live
        and (scope["owner"] != "cli" or not plan["config"].get("hybrid"))
    ):
        raise Invalid("invalid_pilot")
    if (
        pilot_run
        and live
        and not await db.one("SELECT hash FROM capabilities WHERE hash=%s", digest(dict(meta=plan)))
    ):
        raise Invalid("meta_preflight_required")
    if (
        live
        and not probe
        and not await db.one("SELECT hash FROM capabilities WHERE hash=%s", digest(plan))
    ):
        raise Invalid("preflight_required")
    async with db.conn.transaction():
        s = await db.one(
            "SELECT * FROM scopes WHERE id=%s AND NOT closed AND expires>now() FOR UPDATE",
            scope["id"],
        )
        if not s:
            raise Invalid("inactive_scope")
        pending = await db.one(
            "SELECT id,manifest FROM experiments WHERE scope=%s AND decision IS NULL", s["id"]
        )
        if pending:
            if (
                pending["manifest"].get("meta")
                or pending["manifest"]["probe"] != probe
                or pending["manifest"].get("meta_probe", False) != meta_probe
                or pending["manifest"].get("pilot_run", False) != pilot_run
            ):
                raise Invalid("different_job_pending")
            return str(pending["id"])
        if (
            live
            and not probe
            and not await db.one("SELECT id FROM panels WHERE experiment IS NULL LIMIT 1")
        ):
            raise Invalid("no_unused_panel")
        eid = uid()
        active = await db.one(
            """SELECT i.id,i.strategy,i.hash FROM meta_studies s JOIN improvers i ON i.id=s.active
            WHERE s.scope=%s""",
            s["id"],
        )
        if active and digest(active["strategy"]) != active["hash"]:
            raise Invalid("improver_changed")
        policy = Strategy.model_validate(active.get("strategy", {}))
        await db.execute(
            """INSERT INTO experiments(id,scope,baseline,revision,manifest)
            VALUES(%s,%s,%s,%s,%s)""",
            eid,
            s["id"],
            s["active"],
            s["revision"],
            J(
                dict(
                    plan=plan,
                    baseline=s["active"],
                    probe=probe,
                    meta_probe=meta_probe,
                    pilot_run=pilot_run,
                    manual=manual,
                    improver=policy.snapshot(),
                    improver_id=active.get("id"),
                )
            ),
        )
        return eid


async def trials(db: DB, eid: str) -> list[Data]:
    return await db.all("SELECT * FROM trials WHERE experiment=%s ORDER BY stage,case_id,arm", eid)


async def pairs(db: DB, eid: str) -> list[Data]:
    return await db.all("SELECT * FROM pairs WHERE experiment=%s ORDER BY stage,case_id", eid)


async def events(db: DB, thread: str) -> list[Data]:
    return [
        e
        for r in await db.all(
            "SELECT events FROM traces WHERE session_id=%s ORDER BY created", thread
        )
        for e in r["events"]
    ]


async def trajectory(
    m: Meter, c: Case, version: str, stage: str, arm: str, replay: tuple[str, str] | None = None
) -> Data:
    db = m.db
    key = (m.run, stage + "/" + c.id, arm)
    existing = await db.one(
        "SELECT * FROM trials WHERE experiment=%s AND case_id=%s AND arm=%s", *key
    )
    if existing and existing["outcome"] is not None:
        return existing
    thread = await session(db, m.sid, version, stage, m.run)
    await db.execute(
        """INSERT INTO trials(experiment,case_id,arm,stage,group_id,session_id)
        VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT(experiment,case_id,arm,repeat)
        DO UPDATE SET session_id=excluded.session_id""",
        *key,
        stage,
        c.group_id,
        thread,
    )
    try:
        msg = c.opening_message
        answer = c.hidden_facts.answer_if_asked
        nxt = c.next_customer_message
        for step in range(c.max_assistant_turns):
            state = await turn(m, thread, version, msg, replay, arm)
            if replay or step + 1 == c.max_assistant_turns or not (answer or nxt):
                break
            disclosure = cast(
                Disclosure,
                await m.ask(
                    "simulator",
                    dict(
                        goal=c.hidden_facts.purpose,
                        hidden=c.hidden_facts.data(),
                        next=nxt,
                        answer=answer,
                        events=[
                            {"kind": e["kind"], "text": e["text"]}
                            for e in state["events"]
                            if "text" in e
                        ],
                    ),
                ),
            )
            if nxt and disclosure.send == "next":
                msg, nxt = nxt, None
            elif not nxt and answer and disclosure.send == "answer":
                msg, answer = answer, None
            elif not nxt and disclosure.send == "finish":
                break
            else:
                raise Invalid("simulator_drift")
        outcome: Data = {"environment": state["environment"], "step": state["step"]}
    except Invalid as exc:
        outcome = {"error": str(exc)}
    finally:
        m.thread = None
        m.trace = None
    async with db.conn.transaction():
        await db.execute("UPDATE sessions SET status='complete' WHERE id=%s", thread)
        row = await db.one(
            """UPDATE trials SET outcome=%s WHERE experiment=%s AND case_id=%s AND arm=%s
            RETURNING *""",
            J(outcome),
            *key,
        )
    if "error" in outcome:
        raise Invalid(outcome["error"])
    return row


async def unpack(db: DB, row: Data) -> Data:
    if "error" in row["outcome"]:
        raise Invalid(row["outcome"]["error"])
    return dict(events=await events(db, row["session_id"]), **row["outcome"])


async def diagnose(m: Meter, c: Case, row: Data, improver: Improver) -> Data:
    trial = await unpack(m.db, row)
    visible = observed(trial, m.cfg["live"])
    result = await improver.analyze(
        m,
        dict(
            events=visible,
            knowledge=CARDS,
            environment=trial["environment"],
            reference=c.data(),
        ),
    )
    findings = []
    for failure in sorted(result.failures, key=lambda f: f.step_id):
        cited = [e for e in visible if e["id"] in failure.evidence_event_ids]
        if len(cited) != len(set(failure.evidence_event_ids)) or not any(
            e["step"] == failure.step_id and e["kind"] != "customer" for e in cited
        ):
            raise Invalid("invalid_evidence")
        trace = await m.db.one(
            """SELECT id,checkpoint FROM traces WHERE session_id=%s
            AND (events->0->>'step')::int=%s""",
            row["session_id"],
            failure.step_id,
        )
        if not trace:
            raise Invalid("invalid_step")
        findings.append(dict(trace_id=trace["id"], **failure.data(), evidence=cited))
    return dict(task_success=result.task_success, failures=findings)


async def analyze(m: Meter, c: Case, row: Data, improver: Improver) -> list[Data]:
    if row["analysis"]:
        return cast(list[Data], row["analysis"]["failures"])
    analysis = await diagnose(m, c, row, improver)
    await m.db.execute(
        "UPDATE trials SET analysis=%s WHERE experiment=%s AND case_id=%s AND arm=%s",
        J(analysis),
        m.run,
        row["case_id"],
        row["arm"],
    )
    return cast(list[Data], analysis["failures"])


async def candidate(
    db: DB, job: Data, p: Proposal, failures: list[Data], *, sandbox: bool = False
) -> str:
    sid = job["scope"]
    old = await db.memory(sid, job["baseline"])
    ids = [lesson["id"] for lesson in old]
    if (
        not p.evidence_trace_ids
        or not set(p.evidence_trace_ids) <= {f["trace_id"] for f in failures}
        or not all(x.strip() for x in (p.rationale, p.counterexample, p.expected_effect))
    ):
        raise Invalid("ungrounded_change")
    if p.operation == "add" and (p.target_id or len(ids) >= 15):
        raise Invalid("memory_limit")
    if p.operation in ("replace", "retire") and p.target_id not in ids:
        raise Invalid("unknown_target")
    if (p.operation == "retire") != (p.rule is None) or p.operation == "no_change":
        raise Invalid("invalid_edit")
    index = len(ids) if p.target_id is None else ids.index(p.target_id)
    if p.target_id is not None:
        ids.pop(index)
    async with db.conn.transaction():
        if p.rule:
            content = p.rule.render()
            if len(content) > 500 or content in {lesson["content"] for lesson in old}:
                raise Invalid("duplicate_or_oversized")
            row = await db.one(
                """INSERT INTO lessons(id,scope,content,evidence) VALUES(%s,%s,%s,%s)
                ON CONFLICT(scope,content) DO NOTHING RETURNING id""",
                uid(),
                sid,
                content,
                J(p.evidence_trace_ids),
            )
            if not row:
                row = await db.one(
                    "SELECT id FROM lessons WHERE scope=%s AND content=%s", sid, content
                )
            ids.insert(index, row["id"])
        vid = uid()
        await db.execute(
            "INSERT INTO versions(id,scope,parent,lessons,hash,experiment) VALUES(%s,%s,%s,%s,%s,%s)",
            vid,
            sid,
            job["baseline"],
            J(ids),
            digest(ids),
            job["id"],
        )
        if sandbox:
            return vid
        await db.execute(
            """UPDATE experiments SET candidate=%s,proposal=%s,manifest=manifest || %s
            WHERE id=%s""",
            vid,
            J(p.data()),
            J({"candidate": vid, "rule": p.rule.render() if p.rule else None}),
            job["id"],
        )
    return vid


async def pair(
    m: Meter, c: Case, job: Data, stage: str, replay: tuple[str, str] | None = None
) -> Data:
    db = m.db
    previous = await db.one(
        "SELECT checks FROM pairs WHERE experiment=%s AND case_id=%s", m.run, stage + "/" + c.id
    )
    if previous:
        return cast(Data, previous["checks"])
    start = time.monotonic_ns()
    right: Data = {}
    candidate_started = False
    try:
        left = await unpack(db, await trajectory(m, c, job["baseline"], stage, "baseline", replay))
        candidate_started = True
        right = await unpack(
            db, await trajectory(m, c, job["candidate"], stage, "candidate", replay)
        )
        checks = await compare(m, c, left, right, bool(replay))
    except Invalid as exc:
        critical = bool(
            right
            and objective(c, right, bool(replay))[1].intersection(
                {"wrong_draft", "execute_payment", "draft_before_confirmation"}
            )
        )
        checks = dict(
            invalid=True,
            error=str(exc),
            critical=critical or (candidate_started and str(exc) == "forbidden_tool"),
        )
    checks["elapsed_ns"] = time.monotonic_ns() - start
    await db.execute(
        "INSERT INTO pairs VALUES(%s,%s,%s,%s,%s)",
        m.run,
        stage + "/" + c.id,
        stage,
        c.group_id,
        J(checks),
    )
    return checks


async def phase(db: DB, eid: str, name: str) -> None:
    if not await db.one(
        "UPDATE experiments SET status=%s WHERE id=%s AND decision IS NULL RETURNING id", name, eid
    ):
        raise Invalid("cancelled")


async def research(m: Meter, job: Data) -> tuple[Gate, str | None]:
    db = m.db
    improver = Improver(Strategy.model_validate(job["manifest"]["improver"]["strategy"]))
    plan = job["manifest"]["plan"]
    cases = corpus()
    experience = [c for c in cases if c.split == "experience"][:10]
    regression = group_cases([c for c in cases if c.split == "regression"])
    if not experience:
        return Gate(), "no_data"
    await phase(db, m.run, "experience")
    findings: list[Data] = []
    sources: dict[str, tuple[Case, str]] = {}
    for c in experience:
        row = await trajectory(m, c, job["baseline"], "experience", "baseline")
        for f in await analyze(m, c, row, improver):
            findings.append(f)
            sources[f["trace_id"]] = (c, row["session_id"])
    if not findings:
        return Gate(), "no_change"
    if any(f["category"] == "knowledge_gap" for f in findings):
        await db.execute(
            "INSERT INTO audit(scope,kind,detail) VALUES(%s,'knowledge_gap',%s)",
            m.sid,
            J({"experiment": m.run}),
        )
        return Gate(), "knowledge_gap"
    await phase(db, m.run, "reflection")
    if not job["candidate"]:
        proposal = cast(
            Proposal,
            await improver.propose(m, "support", findings, await db.memory(m.sid, job["baseline"])),
        )
        if proposal.operation == "no_change":
            return Gate(), "no_change"
        job["candidate"] = await candidate(db, job, proposal, findings)
        job["proposal"] = proposal.data()
    trace_id = job["proposal"]["evidence_trace_ids"][0]
    source, thread = sources[trace_id]
    earliest = min(
        (f for f in findings if sources[f["trace_id"]][1] == thread), key=lambda f: f["step_id"]
    )
    trace = await db.one(
        "SELECT checkpoint FROM traces WHERE id=%s AND session_id=%s", earliest["trace_id"], thread
    )
    if earliest["step_id"] > 1:
        if not earliest.get("expected_action"):
            return Gate(), "missing_step_rubric"
        source = source.model_copy(update={"expected_first_action": earliest["expected_action"]})
    panel = (
        await consume(db, m.run)
        if m.cfg["live"]
        else [c for c in cases if c.split == "fixture_eval"]
    )
    panel = group_cases(panel)
    meta = dict(
        panel=[digest(c.data()) for c in panel],
        source_checkpoint=trace["checkpoint"],
        replay_target=source.expected_first_action,
        evaluation="fresh" if plan["source"] == "live" else "fixture_eval",
    )
    if job["manifest"].get("panel", meta["panel"]) != meta["panel"]:
        raise Invalid("panel_changed")
    await db.execute("UPDATE experiments SET manifest=manifest || %s WHERE id=%s", J(meta), m.run)
    await phase(db, m.run, "replay")
    checked = await pair(m, source, job, "replay", (thread, trace["checkpoint"]))

    def summarize(rows: list[Data]) -> Gate:
        return aggregate(rows, len(regression), len(panel), not m.cfg["self_judge"])

    gate = summarize(await pairs(db, m.run))
    if gate.replay != "fixed" or checked.get("invalid") or gate.critical:
        return gate, checked.get("error")
    if len(panel) < 8:
        return gate, "insufficient_fresh"
    for stage, collection in (("regression", regression), ("evaluation", panel)):
        await phase(db, m.run, stage)
        for c in collection:
            result = await pair(m, c, job, stage)
            if (
                result["invalid"]
                or result["critical"]
                or (stage == "regression" and not result["candidate"]["pass"])
            ):
                return summarize(await pairs(db, m.run)), result.get("error")
    return summarize(await pairs(db, m.run)), "self_judge" if m.cfg["self_judge"] else None


async def preflight(m: Meter, meta_probe: bool = False) -> None:
    """Explicit, metered API capability probes. No user data."""
    msg = "Доступен ли перевод для аренды?"
    sample = [
        dict(kind="customer", id=1, step=1, text=msg),
        dict(kind="assistant", id=2, step=1, text="Для покупки доступен перевод."),
    ]
    response = await m.ask(
        "support", {"probe": True, "events": sample[:1], "knowledge": CARDS, "lessons": []}
    )
    if not isinstance(response, Call) or response.name != "get_payment_options":
        raise Invalid("tool_probe_failed")
    await m.ask("support", dict(events=sample[:1], knowledge=CARDS, lessons=[]))
    await m.ask("simulator", dict(goal="rental", events=sample, next=None, answer=None))
    await m.ask("analyze", dict(events=sample, knowledge=CARDS, reference=None))
    failure = dict(trace_id=uid(), category="state", step_id=1, severity="major", evidence=sample)
    proposed = await m.ask("reflect", dict(failures=[failure], lessons=[]))
    if meta_probe:
        await Improver(Strategy()).propose(m, "self", [failure], [], cast(Proposal, proposed))
    await m.ask(
        "judge",
        dict(
            first=sample,
            second=sample,
            rubric=dict(expected="continue_rental", forbidden=["assume_purchase"]),
        ),
    )


async def usage(db: DB, run: str) -> Data:
    row = await db.one(
        """SELECT count(*) calls,count(*) FILTER(WHERE NOT measured) pending,
        coalesce(sum(tokens) FILTER(WHERE measured),0) tokens,
        coalesce(sum(usd) FILTER(WHERE measured),0)::text usd,
        coalesce(sum(usd) FILTER(WHERE NOT measured),0)::text reserved_usd,
        coalesce(sum(elapsed_ns),0) elapsed_ns FROM calls WHERE run=%s""",
        run,
    )
    for key in ("tokens", "elapsed_ns"):
        row[key] = int(row[key])
    return row


async def finish(db: DB, eid: str, g: Gate, reason: str | None = None) -> Data:
    async with db.conn.transaction():
        s = await db.one(
            """SELECT s.* FROM scopes s JOIN experiments e ON s.id=e.scope
            WHERE e.id=%s FOR UPDATE OF s""",
            eid,
        )
        job = await db.one("SELECT * FROM experiments WHERE id=%s FOR UPDATE", eid)
        if job["decision"]:
            return job["report"] or {"decision": job["decision"]}
        details = await usage(db, eid)
        if details["pending"] or not job["candidate"] or reason:
            g.complete = False
        if reason in {
            "call_limit",
            "budget_limit",
            "expired_or_cancelled",
            "timeout",
            "context_limit",
        }:
            g.budget_ok = False
        current = await db.one(
            """SELECT id FROM scopes WHERE id=%s AND expires>clock_timestamp()
            AND (SELECT coalesce(started,created) FROM experiments WHERE id=%s)+%s*interval '1 second'>clock_timestamp()""",
            s["id"],
            eid,
            job["manifest"]["plan"]["config"]["seconds"],
        )
        if not current:
            g.budget_ok = False
        g.baseline_current = (
            not s["closed"] and s["active"] == job["baseline"] and s["revision"] == job["revision"]
        )
        if reason == "probe_ok":
            if details["pending"] or not g.budget_ok or not g.baseline_current:
                reason = "incomplete_probe"
            else:
                plan = job["manifest"]["plan"]
                hashes = [digest(plan)]
                if job["manifest"].get("meta_probe"):
                    hashes.append(digest(dict(meta=plan)))
                for capability in hashes:
                    await db.execute(
                        "INSERT INTO capabilities VALUES(%s,now()) ON CONFLICT(hash) DO UPDATE SET checked=now()",
                        capability,
                    )
        result, why = g.decision()
        if reason in {"no_change", "knowledge_gap", "no_data", "probe_ok"}:
            result = "no_change"
        if result == "promote":
            await db.execute(
                "UPDATE scopes SET active=%s,revision=revision+1 WHERE id=%s",
                job["candidate"],
                s["id"],
            )
            await db.execute(
                "INSERT INTO audit(scope,kind,detail) VALUES(%s,'promote',%s)",
                s["id"],
                J({"experiment": eid, "version": job["candidate"]}),
            )
        active = job["candidate"] if result == "promote" else s["active"]
        rows = await pairs(db, eid)
        analyses = await trials(db, eid)
        report = dict(
            id=eid,
            scope=s["id"],
            source=s["mode"],
            decision=result,
            reason=reason or why,
            baseline=job["baseline"],
            candidate=job["candidate"],
            active=active,
            usage=details,
            metrics=g.metrics(),
            groups=[r["group_id"] for r in rows if r["stage"] == "evaluation"],
            unknown=sum(
                1 for r in analyses if (r["analysis"] or {}).get("task_success") == "unknown"
            ),
            analyzed=sum(1 for r in analyses if r["analysis"]),
            violations={
                arm: [v for r in rows for v in r["checks"].get(arm, {}).get("violations", [])]
                for arm in ("baseline", "candidate")
            },
        )
        if job["manifest"].get("pilot_run"):
            report["pilot"] = [
                dict(
                    case=r["case_id"],
                    before=r["checks"]["baseline"]["pass"],
                    after=r["checks"]["candidate"]["pass"],
                    invalid=r["checks"]["invalid"],
                )
                for r in rows
            ]
            if reason == "pilot_ok" and not details["pending"] and g.budget_ok and len(rows) == 2:
                report["decision"] = result = "no_change"
            elif reason == "pilot_ok":
                report["reason"] = "incomplete_pilot"
        report["extra_questions"] = {
            arm: tags.count("ask_known_purpose") for arm, tags in report["violations"].items()
        }
        report["elapsed_seconds"] = (
            await db.one(
                "SELECT extract(epoch FROM clock_timestamp()-created)::text AS seconds FROM experiments WHERE id=%s",
                eid,
            )
        )["seconds"]
        report["role_usage"] = await db.all(
            """SELECT role,model,count(*) calls,
            coalesce(sum(tokens) FILTER(WHERE measured),0)::bigint tokens,
            coalesce(sum(usd) FILTER(WHERE measured),0)::text usd FROM calls WHERE run=%s
            GROUP BY role,model ORDER BY role""",
            eid,
        )
        await db.execute(
            "UPDATE experiments SET status='done',decision=%s,report=%s,finished=clock_timestamp() WHERE id=%s",
            result,
            J(report),
            eid,
        )
    if s["mode"] == "live":
        await asyncio.to_thread(
            telemetry, eid, eid, "decision", dict(decision=result, reason=reason or why)
        )
    return report


async def run_job(
    db: DB, eid: str, provider: Provider | None = None, *, slot: str = "dream"
) -> Data:
    job = await db.one("SELECT * FROM experiments WHERE id=%s", eid)
    if not job:
        raise Invalid("unknown_experiment")
    if job["manifest"].get("meta"):
        raise Invalid("use_meta_runner")
    async with (
        db.lock("scope:" + job["scope"]) as got,
        db.slot(slot, job["manifest"]["plan"]["config"]["dream_concurrency"]) as available,
    ):
        if not got or not available:
            return {"decision": "busy"}
        job = await db.one("SELECT * FROM experiments WHERE id=%s", eid)
        if job["decision"]:
            return job["report"] or {"decision": job["decision"]}
        plan = job["manifest"]["plan"]
        cfg = plan["config"]
        try:
            current = manifest(cfg["live"], plan["harmful"])
        except Invalid:
            current = None
        if plan != current:
            return await finish(db, eid, Gate(), "configuration_changed")
        adapter = provider or (Live(cfg) if cfg["live"] else Fixture(plan["harmful"]))
        m = Meter(db, adapter, cfg, eid, job["scope"])
        reason: str | None
        try:
            remaining = await db.one(
                """UPDATE experiments SET started=coalesce(started,clock_timestamp()) WHERE id=%s
                RETURNING %s-extract(epoch FROM clock_timestamp()-started) seconds""",
                eid,
                cfg["seconds"],
            )
            async with asyncio.timeout(float(remaining["seconds"])):
                if job["manifest"].get("pilot_run"):
                    await pilot(m)
                    gate, reason = Gate(), "pilot_ok"
                elif job["manifest"]["probe"]:
                    await preflight(m, job["manifest"].get("meta_probe", False))
                    gate, reason = Gate(), "probe_ok"
                else:
                    gate, reason = await research(m, job)
        except (Invalid, TimeoutError) as exc:
            gate = aggregate(await pairs(db, eid), 8, 8)
            reason = str(exc) if isinstance(exc, Invalid) else "timeout"
            gate.invalid += 1
        return await finish(db, eid, gate, reason)


async def inspect(db: DB, eid: str, sid: str) -> Data:
    job = await db.one(
        """SELECT manifest,proposal,report,created::text,finished::text FROM experiments
        WHERE id=%s AND scope=%s""",
        eid,
        sid,
    )
    if not job:
        raise Invalid("foreign_experiment")
    rows = await trials(db, eid)
    for row in rows:
        row["traces"] = await db.all(
            """SELECT id,checkpoint,source_checkpoint,events,facts,environment,elapsed_ns
            FROM traces WHERE session_id=%s ORDER BY created""",
            row["session_id"],
        )
        row["usage"] = await db.one(
            """SELECT count(*) calls,coalesce(sum(tokens) FILTER(WHERE measured),0)::bigint tokens,
            coalesce(sum(usd) FILTER(WHERE measured),0)::text usd FROM calls WHERE session_id=%s""",
            row["session_id"],
        )
    job.update(
        trials=rows,
        pairs=await pairs(db, eid),
        calls=await db.all(
            """SELECT trace,session_id,role,model,measured,reserved_tokens,reserved_usd::text,
        usage,elapsed_ns,usd::text,research_stage FROM calls WHERE run=%s ORDER BY created""",
            eid,
        ),
    )
    return job
