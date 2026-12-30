"""Manual, resumable RSI rounds in the existing application and budget ledger."""

from __future__ import annotations

import asyncio
import os

from psycopg.types.json import Jsonb as J

from .contracts import Data, Invalid, digest, uid
from .db import DB
from .experiment import inspect, manifest
from .improver import Strategy
from .meta_benchmark import Benchmark, panels
from .meta_fixture import MetaFixture
from .meta_metrics import MetaMeter, ledger, statistics
from .provider import Live, Provider, authorized, round_access, telemetry


async def version(db: DB, sid: str, vid: str) -> Strategy:
    record = await db.one("SELECT strategy,hash FROM improvers WHERE id=%s AND scope=%s", vid, sid)
    if not record or digest(record["strategy"]) != record["hash"]:
        raise Invalid("unknown_improver")
    return Strategy.model_validate(record["strategy"])


async def prepare(db: DB, scope: Data, repair: bool = False) -> str:
    sid = scope["id"]
    live = scope["mode"] == "live"
    if (
        live
        and os.getenv("OFFLINE_RSI") != "1"
        and (repair or scope["owner"] != "cli" or not authorized("cli", False))
    ):
        raise Invalid("paid_disabled")
    plan = manifest(live)
    cfg = plan["config"]
    owner = cfg.get("local_owner", "cli")
    if live and (repair or scope["owner"] != owner or not round_access(owner, cfg)):
        raise Invalid("paid_disabled")
    if plan["config"]["self_judge"]:
        raise Invalid("independent_judge_required")
    if cfg.get("offline_rsi"):
        from . import qwen

        await asyncio.to_thread(qwen.available)
    elif live and not await db.one(
        "SELECT hash FROM capabilities WHERE hash=%s", digest(dict(meta=plan))
    ):
        raise Invalid("meta_preflight_required")
    protocol = digest(dict(plan=plan, repair=repair, design="paired-prequential-v1"))
    async with db.conn.transaction():
        s = await db.one(
            """SELECT * FROM scopes WHERE id=%s AND owner=%s AND mode=%s
            AND NOT closed AND expires>now() FOR UPDATE""",
            sid,
            scope["owner"],
            scope["mode"],
        )
        if not s:
            raise Invalid("inactive_scope")
        study = await db.one("SELECT * FROM meta_studies WHERE scope=%s FOR UPDATE", sid)
        if not study:
            seed = uid()
            await db.execute(
                "INSERT INTO improvers(id,scope,strategy,hash) VALUES(%s,%s,%s,%s)",
                seed,
                sid,
                J(Strategy().data()),
                digest(Strategy().data()),
            )
            study = await db.one(
                """INSERT INTO meta_studies(scope,seed,active,support,protocol)
                VALUES(%s,%s,%s,%s,%s) RETURNING *""",
                sid,
                seed,
                seed,
                s["active"],
                protocol,
            )
        if study["protocol"] != protocol:
            raise Invalid("study_configuration_changed")
        pending = await db.one(
            "SELECT id,manifest FROM experiments WHERE scope=%s AND decision IS NULL", sid
        )
        if pending:
            if not pending["manifest"].get("meta"):
                raise Invalid("different_job_pending")
            return str(pending["id"])
        eid = uid()
        if live:
            reserved = await db.one(
                """UPDATE meta_panels SET experiment=%s WHERE id=(
                SELECT id FROM meta_panels WHERE experiment IS NULL ORDER BY created,id LIMIT 1
                FOR UPDATE SKIP LOCKED) RETURNING id""",
                eid,
            )
            if not reserved:
                raise Invalid("meta_panel_required")
        selection, holdout = await panels(db, eid, live)
        iteration = (await db.one("SELECT count(*)+1 AS i FROM meta_rounds WHERE scope=%s", sid))[
            "i"
        ]
        fixed = await version(db, sid, study["seed"])
        current = await version(db, sid, study["active"])
        memory = await db.memory(sid, study["support"])
        snapshot = dict(
            meta=True,
            manual=True,
            probe=False,
            repair=repair,
            plan=plan,
            iteration=iteration,
            protocol=protocol,
            fixed=fixed.snapshot(),
            incumbent=current.snapshot(),
            incumbent_id=study["active"],
            fixed_id=study["seed"],
            baseline=study["support"],
            support_hash=digest([lesson["content"] for lesson in memory]),
            support_memory=memory,
            selection=[digest(c.data()) for c in selection],
            holdout=[digest(c.data()) for c in holdout],
            allocation="equal halves; shared split equally; mutation and challenger charged to adaptive",
            endpoint="pre-existing fixed vs incumbent on unopened holdout",
        )
        await db.execute(
            "INSERT INTO experiments(id,scope,baseline,revision,manifest) VALUES(%s,%s,%s,%s,%s)",
            eid,
            sid,
            study["support"],
            s["revision"],
            J(snapshot),
        )
        await db.execute(
            """INSERT INTO meta_rounds(experiment,scope,iteration,incumbent,revision)
            VALUES(%s,%s,%s,%s,%s)""",
            eid,
            sid,
            iteration,
            study["active"],
            study["revision"],
        )
        return eid


async def finalize(db: DB, eid: str, report: Data) -> Data:
    async with db.conn.transaction():
        data = await db.one(
            """SELECT r.*,m.active,m.revision current_revision,e.decision,e.report,
            s.closed,s.expires<=clock_timestamp() expired,s.revision<>e.revision support_stale,
            clock_timestamp()>=e.created+(e.manifest->'plan'->'config'->>'seconds')::int*interval '1 second' timed_out
            FROM meta_rounds r JOIN meta_studies m USING(scope) JOIN scopes s ON s.id=r.scope
            JOIN experiments e ON e.id=r.experiment WHERE r.experiment=%s FOR UPDATE OF s,m,e""",
            eid,
        )
        if data["decision"]:
            return data["report"] or dict(decision=data["decision"], complete=False)
        costs = await ledger(db, eid)
        if data["closed"] or data["expired"] or data["timed_out"] or int(costs["total"]["pending"]):
            report.update(decision="insufficient", complete=False)
            if not report.get("error"):
                report.update(error="pending_or_expired")
        if (
            data["current_revision"] != data["revision"]
            or data["active"] != data["incumbent"]
            or data["support_stale"]
        ):
            report.update(decision="stale", complete=False, error="baseline_changed")
        active = data["active"]
        if report["complete"] and report["decision"] == "promote":
            active = data["challenger"]
            await version(db, data["scope"], active)
            await db.execute(
                "UPDATE meta_studies SET active=%s,revision=revision+1 WHERE scope=%s",
                active,
                data["scope"],
            )
            await db.execute(
                "INSERT INTO audit(scope,kind,detail) VALUES(%s,'meta_promote',%s)",
                data["scope"],
                J(dict(experiment=eid, parent=data["incumbent"], version=active)),
            )
        report.update(
            id=eid,
            scope=data["scope"],
            iteration=data["iteration"],
            incumbent=data["incumbent"],
            challenger=data["challenger"],
            active=active,
            ledger=costs,
        )
        await db.execute(
            """UPDATE experiments SET status='done',decision=%s,report=%s,
                         finished=clock_timestamp() WHERE id=%s""",
            report["decision"],
            J(report),
            eid,
        )
        return report


async def run_round(db: DB, eid: str, provider: Provider | None = None) -> Data:
    job = await db.one("SELECT * FROM experiments WHERE id=%s AND manifest->>'meta'='true'", eid)
    if not job:
        raise Invalid("unknown_meta_round")
    snap = job["manifest"]
    plan = snap["plan"]
    cfg = plan["config"]
    owner = cfg.get("local_owner", "cli")
    if cfg["live"] and (provider is not None or not round_access(owner, cfg)):
        raise Invalid("paid_disabled")
    async with (
        db.lock("scope:" + job["scope"]) as got,
        db.slot("dream", cfg["dream_concurrency"]) as available,
    ):
        if not got or not available:
            raise Invalid("busy")
        latest = await db.one("SELECT decision,report FROM experiments WHERE id=%s", eid)
        if latest["decision"]:
            return latest["report"] or dict(decision=latest["decision"], complete=False)
        adapter = provider or (Live(cfg) if cfg["live"] else MetaFixture(snap["repair"]))
        m = MetaMeter(db, adapter, cfg, eid, job["scope"])
        try:
            if plan != manifest(cfg["live"]):
                raise Invalid("configuration_changed")
            if snap["baseline"] != job["baseline"] or snap["support_memory"] != await db.memory(
                job["scope"], job["baseline"]
            ):
                raise Invalid("support_snapshot_changed")
            for name in ("fixed", "incumbent"):
                policy = await version(db, job["scope"], snap[name + "_id"])
                if policy.snapshot() != snap[name]:
                    raise Invalid("strategy_snapshot_changed")
            selection, holdout = await panels(db, eid, cfg["live"])
            for name, group in (("selection", selection), ("holdout", holdout)):
                if snap[name] != [digest(c.data()) for c in group]:
                    raise Invalid("panel_changed")
            remaining = await db.one(
                "SELECT %s-extract(epoch FROM clock_timestamp()-created) seconds FROM experiments WHERE id=%s",
                cfg["seconds"],
                eid,
            )
            async with asyncio.timeout(float(remaining["seconds"])):
                result = await Benchmark(m, job, selection, holdout).execute()
        except (Invalid, TimeoutError) as exc:
            result = dict(
                decision="insufficient",
                complete=False,
                error=str(exc) if isinstance(exc, Invalid) else "timeout",
            )
        report = await finalize(db, eid, result)
        if cfg["live"]:
            await asyncio.to_thread(
                telemetry, eid, eid, "decision", dict(decision=report["decision"], stage="meta")
            )
        return report


async def rollback_improver(db: DB, sid: str, vid: str) -> None:
    async with db.conn.transaction():
        row = await db.one(
            """SELECT m.active FROM meta_studies m JOIN scopes s ON s.id=m.scope
            WHERE m.scope=%s AND NOT s.closed AND s.expires>now() FOR UPDATE""",
            sid,
        )
        if not row or not await db.one(
            """WITH RECURSIVE ancestors AS (
            SELECT id,parent FROM improvers WHERE id=%s AND scope=%s UNION ALL
            SELECT i.id,i.parent FROM improvers i JOIN ancestors a ON i.id=a.parent WHERE i.scope=%s)
            SELECT id FROM ancestors WHERE id=%s""",
            row["active"],
            sid,
            sid,
            vid,
        ):
            raise Invalid("not_ancestor")
        await db.execute(
            "UPDATE meta_studies SET active=%s,revision=revision+1 WHERE scope=%s", vid, sid
        )
        await db.execute(
            "INSERT INTO audit(scope,kind,detail) VALUES(%s,'meta_rollback',%s)",
            sid,
            J({"from": row["active"], "to": vid}),
        )


async def study_report(db: DB, sid: str) -> Data:
    study = await db.one("SELECT * FROM meta_studies WHERE scope=%s", sid)
    if not study:
        raise Invalid("unknown_study")
    rows = await db.all(
        """SELECT e.id,e.report FROM experiments e JOIN meta_rounds r ON e.id=r.experiment
         WHERE r.scope=%s ORDER BY r.iteration""",
        sid,
    )
    runs = []
    for row in rows:
        artifact = await inspect(db, row["id"], sid)
        artifact["steps"] = {
            s["step"]: s["result"]
            for s in await db.all(
                "SELECT * FROM meta_steps WHERE experiment=%s ORDER BY step", row["id"]
            )
        }
        runs.append(artifact)
    summaries = []
    for row in rows:
        summaries.append(row["report"] or dict(complete=False, ledger=await ledger(db, row["id"])))
    return dict(
        study=study,
        metrics=statistics(summaries),
        rounds=runs,
        support_versions=await db.all(
            """SELECT v.id,v.parent,v.experiment,v.lessons,v.hash FROM versions v
          WHERE v.scope=%s AND (v.id=%s OR v.experiment IN
            (SELECT experiment FROM meta_rounds WHERE scope=%s)) ORDER BY v.created,v.id""",
            sid,
            study["support"],
            sid,
        ),
        lessons=await db.all(
            """SELECT id,content FROM lessons WHERE scope=%s AND id IN
            (SELECT jsonb_array_elements_text(v.lessons) FROM versions v WHERE v.scope=%s AND
             (v.id=%s OR v.experiment IN (SELECT experiment FROM meta_rounds WHERE scope=%s))) ORDER BY id""",
            sid,
            sid,
            study["support"],
            sid,
        ),
        versions=await db.all(
            "SELECT id,parent,strategy,hash,experiment,created::text FROM improvers WHERE scope=%s ORDER BY created",
            sid,
        ),
        audit=await db.all(
            "SELECT kind,detail,created::text FROM audit WHERE scope=%s ORDER BY created", sid
        ),
    )
