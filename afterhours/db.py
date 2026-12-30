from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, cast

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb as J

from .contracts import ROOT, Data, Invalid, digest, uid


class DB:
    def __init__(self, conn: AsyncConnection[Data], checkpoints: AsyncConnection[Data]):
        self.conn = conn
        self.saver = AsyncPostgresSaver(checkpoints)

    async def execute(self, sql: str, *args: Any) -> Any:
        return await self.conn.execute(cast(Any, sql), args or None)

    async def all(self, sql: str, *args: Any) -> list[Data]:
        return cast(list[Data], await (await self.execute(sql, *args)).fetchall())

    async def one(self, sql: str, *args: Any) -> Data:
        return cast(Data, await (await self.execute(sql, *args)).fetchone() or {})

    async def migrate(self) -> None:
        async with self.lock("schema") as got:
            if not got:
                raise Invalid("migration_busy")
            await self.execute(
                "CREATE TABLE IF NOT EXISTS migrations(name text PRIMARY KEY, hash text)"
            )
            for path in sorted((ROOT / "migrations").glob("*.sql")):
                old = await self.one("SELECT hash FROM migrations WHERE name=%s", path.name)
                checksum = digest(path.read_text())
                if old and old["hash"] != checksum:
                    raise Invalid("migration_drift")
                if not old:
                    async with self.conn.transaction():
                        await self.conn.execute(cast(Any, path.read_text()), prepare=False)
                        await self.execute(
                            "INSERT INTO migrations VALUES(%s,%s)", path.name, checksum
                        )
            await self.saver.setup()

    @asynccontextmanager
    async def slot(self, kind: str, limit: int) -> AsyncIterator[bool]:
        for index in range(limit):
            async with self.lock(f"slot:{kind}:{index}") as got:
                if got:
                    yield True
                    return
        yield False

    @asynccontextmanager
    async def lock(self, key: str) -> AsyncIterator[bool]:
        got = (await self.one("SELECT pg_try_advisory_lock(hashtextextended(%s,0)) ok", key))["ok"]
        try:
            yield got
        finally:
            if got:
                await self.execute("SELECT pg_advisory_unlock(hashtextextended(%s,0))", key)

    async def scope(self, owner: str, mode: str = "fixture") -> Data:
        async with self.conn.transaction():
            await self.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", owner)
            current = await self.one(
                "SELECT * FROM scopes WHERE owner=%s AND mode=%s AND NOT closed AND expires>now()",
                owner,
                mode,
            )
            if current:
                return current
            await self.execute(
                "UPDATE scopes SET closed=true WHERE owner=%s AND expires<=now()", owner
            )
            sid, vid = uid(), uid()
            row = await self.one(
                "INSERT INTO scopes(id,owner,mode,active,expires) VALUES(%s,%s,%s,%s,now()+%s*interval '1 hour') RETURNING *",
                sid,
                owner,
                mode,
                vid,
                int(os.getenv("TTL_HOURS", "24")),
            )
            await self.execute(
                "INSERT INTO versions(id,scope,lessons,hash) VALUES(%s,%s,'[]',%s)",
                vid,
                sid,
                digest([]),
            )
            return row

    async def memory(self, sid: str, version: str) -> list[Data]:
        row = await self.one(
            """SELECT coalesce(jsonb_agg(jsonb_build_object('id',l.id,'content',l.content) ORDER BY x.n)
        FILTER(WHERE l.id IS NOT NULL),'[]') AS lessons FROM versions v
        LEFT JOIN LATERAL jsonb_array_elements_text(v.lessons) WITH ORDINALITY x(id,n) ON true
        LEFT JOIN lessons l ON l.id=x.id AND l.scope=v.scope WHERE v.scope=%s AND v.id=%s GROUP BY v.id""",
            sid,
            version,
        )
        if not row:
            raise Invalid("unknown_version")
        return cast(list[Data], row["lessons"])

    async def reset(self, sid: str, owner: str) -> None:
        async with self.conn.transaction():
            row = await self.one(
                "UPDATE scopes SET closed=true,revision=revision+1 WHERE id=%s AND owner=%s RETURNING id",
                sid,
                owner,
            )
            if not row:
                raise Invalid("foreign_scope")
            await self.execute(
                "UPDATE experiments SET decision='cancelled',status='done',finished=now() WHERE scope=%s AND decision IS NULL",
                sid,
            )
            await self.execute("UPDATE sessions SET status='closed' WHERE scope=%s", sid)

    async def rollback(self, sid: str, vid: str) -> None:
        async with self.conn.transaction():
            row = await self.one(
                "SELECT active FROM scopes WHERE id=%s AND NOT closed FOR UPDATE", sid
            )
            if not row or not await self.one(
                """WITH RECURSIVE history AS (
                SELECT id,parent FROM versions WHERE scope=%s AND id=%s UNION ALL
                SELECT v.id,v.parent FROM versions v JOIN history h ON v.id=h.parent WHERE scope=%s)
                SELECT id FROM history WHERE id=%s""",
                sid,
                row["active"],
                sid,
                vid,
            ):
                raise Invalid("not_ancestor")
            await self.execute(
                "UPDATE scopes SET active=%s,revision=revision+1 WHERE id=%s", vid, sid
            )
            await self.execute(
                "INSERT INTO audit(scope,kind,detail) VALUES(%s,'rollback',%s)",
                sid,
                J({"from": row["active"], "to": vid}),
            )

    async def purge(self) -> None:
        for s in await self.all("SELECT id FROM scopes WHERE expires<=now()"):
            async with self.lock("scope:" + s["id"]) as got, self.lock("chat:" + s["id"]) as free:
                if not got or not free:
                    continue
                async with self.conn.transaction():
                    for r in await self.all("SELECT id FROM sessions WHERE scope=%s", s["id"]):
                        await self.saver.adelete_thread(r["id"])
                    await self.execute("DELETE FROM scopes WHERE id=%s", s["id"])
        await self.execute("DELETE FROM processed WHERE created < now() - interval '24 hour'")
        await self.execute(
            "DELETE FROM calls WHERE created < now()-interval '24 hour' AND run NOT IN (SELECT id FROM experiments UNION SELECT id FROM sessions)"
        )


@asynccontextmanager
async def connect() -> AsyncIterator[DB]:
    async def open_db() -> AsyncConnection[Data]:
        return await AsyncConnection.connect(
            os.getenv("DATABASE_URL", ""),
            autocommit=True,
            prepare_threshold=0,
            row_factory=dict_row,
        )

    # The saver issues background pipeline writes even with synchronous graph durability.
    async with await open_db() as conn, await open_db() as checkpoints:
        yield DB(conn, checkpoints)
