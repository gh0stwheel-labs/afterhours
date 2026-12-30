"""Evaluator-only panel import. Templates and ground truth stay out of the public tree."""

import json
from pathlib import Path
from string import Template
from typing import cast

from psycopg import errors
from psycopg.types.json import Jsonb

from .contracts import Case, Data, Invalid, corpus, digest, uid
from .db import DB
from .evaluation import group_cases, verify_splits


def generate(path: Path) -> list[Case]:
    rows = json.loads(path.read_text())
    cases = []
    for row in rows:
        data = row["case"]
        data["opening_message"] = Template(data["opening_message"]).substitute(row["bindings"])
        data.update(group_id=row["parent"], split="fresh", origin="synthetic")
        cases.append(Case.model_validate(data))
    verify_splits(corpus(), cases)
    return group_cases(cases)


async def seal(db: DB, cases: list[Case]) -> str:
    verify_splits(corpus(), cases)
    cases = group_cases(cases)
    if len(cases) < 8:
        raise Invalid("insufficient")
    pid = uid()
    try:
        async with db.conn.transaction():
            for c in cases:
                for identity in (c.group_id, c.opening_message):
                    await db.execute(
                        "INSERT INTO spent_groups VALUES(%s,%s)", digest(identity), pid
                    )
            await db.execute(
                "INSERT INTO panels(id,cases) VALUES(%s,%s)", pid, Jsonb([c.data() for c in cases])
            )
    except errors.UniqueViolation:
        raise Invalid("spent_group") from None
    return pid


async def consume(db: DB, experiment: str) -> list[Case]:
    async with db.conn.transaction():
        panel = await db.one("SELECT cases FROM panels WHERE experiment=%s", experiment)
        if not panel:
            panel = await db.one(
                """UPDATE panels SET experiment=%s WHERE id=(
                SELECT id FROM panels WHERE experiment IS NULL ORDER BY created LIMIT 1
                FOR UPDATE SKIP LOCKED) RETURNING cases""",
                experiment,
            )
        return [Case.model_validate(c) for c in cast(list[Data], panel.get("cases", []))]
