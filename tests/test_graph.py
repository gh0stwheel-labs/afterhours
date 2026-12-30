from afterhours.agent import prefix, session, turn
from afterhours.contracts import uid
from afterhours.db import connect
from afterhours.fixture import CORRECTION, DEPOSIT, Fixture
from afterhours.provider import Meter, profile


async def test_graph():
    async with connect() as db:
        s = await db.scope(uid())
        tid = await session(db, s["id"], s["active"], "chat")
        m = Meter(db, Fixture(), profile(False), tid, s["id"], True)
        await turn(m, tid, s["active"], DEPOSIT)
        final = await turn(m, tid, s["active"], CORRECTION)
        assert final["facts"]["purpose"]["value"] == "purchase"
        row = await db.one(
            "select checkpoint from traces where session_id=%s order by created limit 1", tid
        )
        assert len((await prefix(db, tid, row["checkpoint"]))["events"]) == 1
