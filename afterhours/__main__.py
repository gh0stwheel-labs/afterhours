from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

from .budget import forecast
from .contracts import ROOT, Invalid, uid
from .db import DB, connect
from .experiment import enqueue, inspect, run_job
from .fresh import generate, seal
from .meta import prepare, rollback_improver, run_round, study_report
from .meta_benchmark import seal_pair
from .meta_cost import meta_forecast, probe_forecast
from .pilot import local_check
from .privacy import NOTICE
from .provider import Live, authorized, profile
from .service import worker
from .views import showcase


def emit(value: Any) -> None:
    print(json.dumps(value, indent=2, ensure_ascii=False))


async def export(db: DB, eid: str, sid: str, kind: str | None = None) -> None:
    artifact = await inspect(db, eid, sid)
    if not artifact["report"]:
        raise Invalid("not_finished")
    folder = ROOT / "reports"
    folder.mkdir(exist_ok=True)
    path = folder / (eid + ".json")
    path.write_text(json.dumps(artifact, ensure_ascii=False, indent=2))
    if kind:
        await showcase(db, kind, artifact)
    emit(artifact["report"])
    print("reports/" + path.name)


async def main(args: argparse.Namespace) -> None:
    print(NOTICE, flush=True)
    if args.command == "local-check":
        report = await local_check()
        (ROOT / "reports" / "local-check.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2)
        )
        emit(report)
        return
    if args.command == "worker":
        await worker()
        return
    if args.command == "bot":
        from .telegram import poll

        await poll()
        return
    async with connect() as db:
        match args.command:
            case "meta-seal":
                print(await seal_pair(db, generate(args.selection), generate(args.holdout)))
            case "meta-budget":
                costs = await meta_forecast(db, args.rounds)
                if profile(True, require_key=False).get("hybrid"):
                    costs["pilot"] = await forecast(db, pilot_run=True)
                emit(costs)
                filename = "hybrid-budget.json" if "pilot" in costs else "meta-budget.json"
                (ROOT / "reports" / filename).write_text(json.dumps(costs, indent=2))
            case "meta-rollback":
                await rollback_improver(db, args.scope, args.version)
                print("Active Improver", args.version)
            case "meta-run" | "meta-inspect":
                if args.command == "meta-run":
                    live = args.mode == "live"
                    if live:
                        if not authorized("cli", False):
                            raise Invalid("paid_disabled")
                        if args.rounds != 1 or args.scenario != "neutral":
                            raise Invalid("one_manual_live_round_only")
                        emit(await meta_forecast(db, 1))
                        emit(await Live(profile(True)).availability())
                    if args.rounds < 1:
                        raise Invalid("invalid_horizon")
                    scope = await db.scope("cli" if live else uid(), args.mode)
                    sid = scope["id"]
                    print("Study", sid, flush=True)
                    for _ in range(args.rounds):
                        eid = await prepare(db, scope, args.scenario == "repair")
                        print("Round", eid, flush=True)
                        outcome = await run_round(db, eid)
                        print(
                            outcome["decision"],
                            outcome.get("error") or outcome.get("reason"),
                            flush=True,
                        )
                        if not outcome["complete"]:
                            break
                else:
                    sid = args.scope
                artifact = await study_report(db, sid)
                emit(artifact["metrics"])
                dest = ROOT / "reports" / f"meta-{sid}.json"
                dest.write_text(json.dumps(artifact, ensure_ascii=False, indent=2))
                print("reports/" + dest.name)
                if args.command == "meta-run" and not outcome["complete"]:
                    raise Invalid("incomplete_round")
            case "status":
                status = await db.one("""SELECT (SELECT count(*) FROM panels WHERE experiment IS NULL) available_panels,
                    count(*) FILTER (WHERE live) live_calls,
                    coalesce(sum(usd) FILTER(WHERE live AND measured),0)::text live_usd,
                    coalesce(sum(usd) FILTER(WHERE live AND NOT measured),0)::text reserved_usd FROM calls""")
                emit(
                    dict(
                        meta_panel_pairs=(
                            await db.one(
                                "SELECT count(*) n FROM meta_panels WHERE experiment IS NULL"
                            )
                        )["n"],
                        **status,
                        cli_paid=authorized("cli", False),
                        key_present=bool(os.getenv("OPENAI_API_KEY")),
                        bot_token_present=bool(os.getenv("TELEGRAM_TOKEN")),
                        langfuse_configured=all(
                            os.getenv("LANGFUSE_" + v)
                            for v in ("BASE_URL", "PUBLIC_KEY", "SECRET_KEY")
                        ),
                    )
                )
            case "models":
                emit(await Live(profile(True)).availability())
            case "langfuse":
                if not all(
                    os.getenv("LANGFUSE_" + key) for key in ("PUBLIC_KEY", "SECRET_KEY", "BASE_URL")
                ):
                    raise Invalid("missing_langfuse_credentials")
                from langfuse import get_client

                if not await asyncio.to_thread(get_client().auth_check):
                    raise Invalid("langfuse_auth_failed")
                print("Langfuse authenticated")
            case "budget":
                predicted = await forecast(db)
                emit(predicted)
                (ROOT / "reports" / "budget.json").write_text(json.dumps(predicted, indent=2))
            case "migrate":
                await db.migrate()
                print("Database ready")
            case "purge":
                await db.purge()
            case "seal":
                print(await seal(db, generate(args.file)))
            case "demo":
                for harmful in (False, True):
                    scope = await db.scope(uid())
                    eid = await enqueue(db, scope, harmful, manual=True)
                    result = await run_job(db, eid)
                    if result["decision"] == "busy":
                        raise Invalid("worker_claimed_job")
                    await export(db, eid, scope["id"], "harmful" if harmful else "helpful")
            case "preflight" | "experiment" | "pilot":
                if not authorized("cli", False):
                    raise Invalid("paid_disabled")
                meta_probe = args.command == "preflight" and args.meta
                if args.command == "pilot" and not profile(True).get("hybrid"):
                    raise Invalid("local_launcher_required")
                emit(
                    await probe_forecast(db, profile(True))
                    if meta_probe
                    else await forecast(db, pilot_run=args.command == "pilot")
                )
                emit(await Live(profile(True)).availability())
                scope = await db.scope("cli", "live")
                eid = await enqueue(
                    db,
                    scope,
                    probe=args.command != "experiment",
                    manual=True,
                    meta_probe=meta_probe,
                    pilot_run=args.command == "pilot",
                )
                print("Experiment", eid, flush=True)
                result = await run_job(db, eid)
                if result["decision"] == "busy":
                    raise Invalid("worker_claimed_job")
                await export(db, eid, scope["id"])
                if args.command == "preflight" and result.get("reason") != "probe_ok":
                    raise Invalid("preflight_failed")
                if args.command == "pilot" and result.get("reason") != "pilot_ok":
                    raise Invalid("pilot_incomplete")
            case "rollback":
                await db.rollback(args.scope, args.version)
                print("Active", args.version)
            case "inspect" | "record":
                job = await db.one(
                    "SELECT scope,manifest FROM experiments WHERE id=%s", args.experiment
                )
                if not job:
                    raise Invalid("unknown_experiment")
                if args.command == "record" and (
                    job["manifest"]["plan"]["source"] != "live"
                    or job["manifest"]["probe"]
                    or job["manifest"].get("meta")
                ):
                    raise Invalid("not_a_live_experiment")
                await export(
                    db,
                    args.experiment,
                    job["scope"],
                    "recorded" if args.command == "record" else None,
                )


def parse() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="afterhours")
    sub = parser.add_subparsers(required=True, dest="command")
    meta = sub.add_parser("meta-run")
    meta.add_argument("--mode", choices=["fixture", "live"], default="fixture")
    meta.add_argument("--rounds", type=int, default=1)
    meta.add_argument("--scenario", choices=["neutral", "repair"], default="neutral")
    sub.add_parser("meta-budget").add_argument("--rounds", type=int, default=3)
    sub.add_parser("meta-inspect").add_argument("--scope", required=True)
    restore = sub.add_parser("meta-rollback")
    restore.add_argument("--scope", required=True)
    restore.add_argument("--version", required=True)
    reserve = sub.add_parser("meta-seal")
    reserve.add_argument("--selection", type=Path, required=True)
    reserve.add_argument("--holdout", type=Path, required=True)
    for cmd in (
        "local-check",
        "pilot",
        "worker",
        "bot",
        "migrate",
        "test",
        "experiment",
        "purge",
        "models",
        "langfuse",
        "budget",
        "status",
    ):
        sub.add_parser(cmd)
    sub.add_parser("preflight").add_argument("--meta", action="store_true")
    sub.add_parser("demo").add_argument("--mode", choices=["fixture"], default="fixture")
    sub.add_parser("seal").add_argument("--file", type=Path, default=Path("private/panel.json"))
    for cmd in ("inspect", "record"):
        sub.add_parser(cmd).add_argument("--experiment", required=True)
    rollback = sub.add_parser("rollback")
    rollback.add_argument("--scope", required=True)
    rollback.add_argument("--version", required=True)
    return parser.parse_args()


if __name__ == "__main__":
    args = parse()
    if args.command == "test":
        os.execv(sys.executable, [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"])
    try:
        asyncio.run(main(args))
    except Invalid as exc:
        sys.exit(str(exc))
    except Exception as exc:
        sys.exit("Operation failed: " + type(exc).__name__)
