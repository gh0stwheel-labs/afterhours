import os

import pytest_asyncio

from afterhours.contracts import uid
from afterhours.db import connect


@pytest_asyncio.fixture(scope="session", loop_scope="session", autouse=True)
async def isolated_schema():
    name = "test_" + uid()
    previous = os.environ.get("PGOPTIONS", "")
    async with connect() as admin:
        # Schema isolation does not isolate the application-wide experiment locks.
        # Serialize test sessions on the same database until the admin connection closes.
        await admin.execute("SELECT pg_advisory_lock(hashtextextended('afterhours:pytest',0))")
        await admin.execute(f"CREATE SCHEMA {name}")
        os.environ["PGOPTIONS"] = f"-c search_path={name}"
        try:
            async with connect() as db:
                assert (await db.one("SELECT current_schema() name"))["name"] == name
                await db.migrate()
                await db.migrate()
            yield
        finally:
            os.environ["PGOPTIONS"] = previous
            await admin.execute(f"DROP SCHEMA {name} CASCADE")
