import asyncio
import logging
from typing import cast

from .agent import session, turn
from .contracts import Data, Invalid, Transient, digest
from .db import DB, connect
from .experiment import manifest, run_job
from .fixture import Fixture
from .privacy import clean
from .provider import Live, Meter, profile


async def chat(db: DB, scope: Data, text: str) -> str:
    clean(text)
    live = scope["mode"] == "live"
    cfg = profile(live)
    if live and not await db.one(
        "SELECT hash FROM capabilities WHERE hash=%s", digest(manifest(True))
    ):
        raise Invalid("preflight_required")
    sid = scope["id"]
    async with db.lock("chat:" + sid) as got:
        if not got:
            raise Invalid("busy")
        row = await db.one(
            "SELECT id,version FROM sessions WHERE origin='chat' AND status='active' AND scope=%s",
            sid,
        )
        version = str(row.get("version", scope["active"]))
        tid = row.get("id") or await session(db, sid, version, "chat")
        meter = Meter(db, Live(cfg) if live else Fixture(), cfg, tid, sid, True)
        try:
            result = await turn(meter, tid, version, text)
        except Transient:
            raise  # the dialogue stays open: the customer can repeat the message
        except Invalid:
            await db.execute("UPDATE sessions SET status='failed' WHERE id=%s", tid)
            raise
        return cast(str, result["events"][-1]["text"])


async def work_once(db: DB) -> bool:
    await db.purge()
    for job in await db.all(
        "SELECT id FROM experiments WHERE decision IS NULL AND manifest->>'manual'='false' ORDER BY created"
    ):
        result = await run_job(db, job["id"])
        if result["decision"] != "busy":
            return True
    return False


async def worker() -> None:
    while True:
        try:
            async with connect() as db:
                while True:
                    if not await work_once(db):
                        await asyncio.sleep(2)
        except Exception as exc:
            logging.error("worker unavailable %s", type(exc).__name__)
            await asyncio.sleep(5)
