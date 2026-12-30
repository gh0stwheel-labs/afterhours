import json

import pytest

from afterhours.contracts import KIT, uid
from afterhours.db import connect
from afterhours.evaluation import Gate
from afterhours.experiment import enqueue, inspect, run_job


@pytest.mark.parametrize(
    "case", json.loads((KIT / "gate-cases.json").read_text()), ids=lambda c: c["id"]
)
def test_gate(case):
    assert Gate(**case["input"]).decision()[0] == case["expected"]


@pytest.mark.parametrize("bad", [False, True])
async def test_full(bad):
    async with connect() as db:
        s = await db.scope(uid())
        eid = await enqueue(db, s, bad)
        result = await run_job(db, eid)
        print(result)
        assert result["decision"] == ("reject" if bad else "promote")
        artifact = await inspect(db, eid, s["id"])
        if bad:
            assert result["active"] == s["active"]
            assert "ask_known_purpose" in result["violations"]["candidate"]
        else:
            assert (result["metrics"]["baseline"], result["metrics"]["candidate"]) == (5, 7)
            assert len(artifact["pairs"]) == 17
            assert len(await db.memory(s["id"], result["active"])) == 1
