"""Local RSI with three calibrated, blinded, file-based reviews per comparison."""

from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path

from psycopg.types.json import Jsonb

from .blind_pilot import read, write_new
from .contracts import ROOT, Data, Invalid, Judgments, digest, uid
from .db import connect
from .jury import NAMES, calibrated, orders
from .jury import check_answer as validate
from .jury import folder as queue
from .provider import Live, Meter

BASE = ROOT / "reports" / "offline-rsi"


def publish(path: Path, data: Data) -> None:
    temp = path.with_suffix(".tmp")
    write_new(temp, data)
    os.link(temp, path)
    temp.unlink()


async def collect(m: Meter, ab: Data) -> list[Judgments]:
    if not isinstance(m.provider, Live) or not m.cfg.get("offline_rsi"):
        raise Invalid("review_mode_required")
    async with m.provider.review_lock:
        return await dispatch(m, ab)


async def dispatch(m: Meter, ab: Data) -> list[Judgments]:
    folder = BASE / m.run
    paths = [queue() / name for name in NAMES]
    flips = orders()
    ba = dict(ab, first=ab["second"], second=ab["first"])
    async with m.db.conn.transaction():
        calls = [await m.reserve("judge", 0) for _ in paths]
    started = time.monotonic_ns()
    packets = []
    for path, flip, cid in zip(paths, flips, calls, strict=True):
        payload = ba if flip else ab
        packet = dict(id=uid(), **payload)
        packets.append(packet)
        write_new(
            folder / (cid + ".json"),
            dict(reviewer=path.name, flipped=flip, id=packet["id"], digest=digest(packet)),
        )
        publish(path / (packet["id"] + ".task.json"), packet)
    print("Review pending", flush=True)
    results = []
    for path, packet, cid, flip in zip(paths, packets, calls, flips, strict=True):
        submission = path / (packet["id"] + ".answer.json")
        while not submission.exists():
            await asyncio.sleep(0.5)
        try:
            if digest(read(path / (packet["id"] + ".task.json"))) != digest(packet):
                raise Invalid("modified_packet")
            result = validate(packet, read(submission))
        except (ValueError, TypeError, KeyError) as exc:
            raise Invalid("invalid_review") from exc
        await m.db.execute(
            "UPDATE calls SET measured=true,usage=%s,elapsed_ns=%s WHERE id=%s",
            Jsonb(
                dict(
                    external=True,
                    reviewer=path.name,
                    flipped=flip,
                    tokens=None,
                    packet=digest(packet),
                    submission=digest(result.data()),
                )
            ),
            time.monotonic_ns() - started,
            cid,
        )
        results.append(Judgments(first=result.second, second=result.first) if flip else result)
    return results


async def main() -> None:
    from .meta import prepare, run_round, study_report

    if os.environ.get("OFFLINE_RSI") != "1":
        raise Invalid("local_launcher_required")
    async with connect() as db:
        from .provider import profile

        scores = calibrated()
        scope = await db.scope(profile(True)["local_owner"], "live")
        eid = await prepare(db, scope)
        folder = BASE / eid
        folder.mkdir(mode=0o700, parents=True, exist_ok=False)
        print("Run", eid, flush=True)
        write_new(folder / "calibration.json", scores)
        try:
            outcome = await run_round(db, eid)
            print(json.dumps(outcome), flush=True)
        finally:
            write_new(folder / "study.json", await study_report(db, scope["id"]))


if __name__ == "__main__":
    asyncio.run(main())
