"""Offline experiments. The evaluator, ledger and transactions use the production paths."""

from decimal import Decimal
from fractions import Fraction

import pytest
from pydantic import ValidationError

from afterhours.contracts import Invalid, corpus, uid
from afterhours.db import connect
from afterhours.experiment import enqueue, run_job
from afterhours.improver import Strategy, system_prompt
from afterhours.meta import prepare, rollback_improver, run_round, study_report
from afterhours.meta_benchmark import seal_pair
from afterhours.meta_fixture import MetaFixture, transfer_fixture
from afterhours.meta_metrics import MetaMeter, compare_scores, statistics
from afterhours.provider import decode, profile


@pytest.mark.parametrize(
    "bad",
    [
        {"budget": 2},
        {"evaluator": "pass"},
        {"release_gate": True},
        {"rollback": False},
        {"analysis": ["change_business_rules"]},
        {"memory": ["execute_code"]},
        {"examples": 11},
        {"examples": 0},
        {"examples": True},
        {"edit": ["narrow_trigger"] * 2},
        {"order": "hidden_scores"},
    ],
)
def test_closed_mutation_space(bad):
    with pytest.raises(ValidationError):
        Strategy.model_validate(bad)


def test_prompt_boundaries():
    a = Strategy(order="severity", examples=1, memory=["check_tool_evidence"])
    b = Strategy()
    assert (
        a.select([dict(step_id=1, severity="minor"), dict(step_id=2, severity="critical")])[0][
            "step_id"
        ]
        == 2
    )
    for role in ("judge", "simulator", "support"):
        assert system_prompt(role, dict(strategy=a.data(), target="self"), "frozen") == "frozen"
    for role in ("analyze", "reflect"):
        assert system_prompt(role, dict(strategy=a.data()), "x") != system_prompt(
            role, dict(strategy=b.data()), "x"
        )
    with pytest.raises(ValidationError):
        decode("reflect", {"strategy": a.data()}, target_self=True)


class Spy(MetaFixture):
    def __init__(self):
        super().__init__(True)
        self.inputs = []

    def respond(self, role, p):
        if role in {"analyze", "reflect"}:
            self.inputs.append((role, p))
            assert not any(
                c.opening_message in str(p)
                for c in transfer_fixture() + [c for c in corpus() if c.split == "fixture_eval"]
            )
        return super().respond(role, p)


async def test_recursive_lineage_frozen_control_and_rollback():
    async with connect() as db:
        s = await db.scope(uid())
        sid = s["id"]
        a = await prepare(db, s, True)
        assert await prepare(db, s, True) == a
        with pytest.raises(Invalid, match="different_job_pending"):
            await enqueue(db, s, manual=True)
        with pytest.raises(Invalid, match="use_meta_runner"):
            await run_job(db, a)
        first = await run_round(db, a, Spy())
        assert first["decision"] == "promote"
        assert first["paired"]["delta"] == "0"
        assert first["selection"]["paired"]["delta"] == "1/4"
        assert first["arms"]["fixed"]["regressed"]
        assert first == await run_round(db, a)
        b = await prepare(db, s, True)
        spy = Spy()
        second = await run_round(db, b, spy)
        assert second["reason"] == "identical_support"
        assert second["paired"] == dict(n=8, before=5, after=7, wins=2, losses=0, delta="1/4")
        assert second["active"] == second["incumbent"] == first["challenger"]
        study = await study_report(db, sid)
        x, y = study["rounds"]
        assert y["steps"]["mutation"]["parent"] == first["active"]
        assert y["manifest"]["fixed"] == x["manifest"]["fixed"] == x["manifest"]["incumbent"]
        assert y["manifest"]["incumbent"] == x["steps"]["mutation"]["snapshot"]
        assert y["manifest"]["baseline"] == x["manifest"]["baseline"] == s["active"]
        assert (await db.scope(s["owner"]))["active"] == s["active"]
        proposals = [p for role, p in spy.inputs if role == "reflect"]
        assert [p["target"] for p in proposals] == ["support", "support", "self", "support"]
        assert proposals[1]["strategy"] == proposals[2]["strategy"] != proposals[0]["strategy"]
        assert proposals[1]["failures"] == proposals[2]["failures"]
        assert proposals[2]["current_proposal"] == y["steps"]["proposal:adaptive"]["proposal"]
        observations = [
            {k: v for k, v in p.items() if k != "strategy"}
            for role, p in spy.inputs
            if role == "analyze"
        ]
        n = len(observations) // 3
        assert n and observations[:n] == observations[n : 2 * n] == observations[2 * n :]
        assert study["metrics"]["optimizer"]["success_rate"] == "1/2"
        assert study["metrics"]["fixed"]["regression_rate"] == "1"
        assert study["metrics"]["adaptive"]["completion_gain_per_usd"] is None
        assert study["metrics"]["mean_paired_advantage"] == "1/8"
        assert study["metrics"]["after_initial_iteration"] == "1/4"
        assert len(study["versions"]) == 3
        assert len(y["calls"]) == int(second["ledger"]["total"]["calls"])
        assert all(c["research_stage"] for c in y["calls"])
        for r in (first, second):
            ledger = r["ledger"]
            assert Decimal(ledger["fixed"]["calls"]) + Decimal(
                ledger["adaptive"]["calls"]
            ) == Decimal(ledger["total"]["calls"])
            assert Decimal(ledger["adaptive"]["calls"]) <= 150
            assert Decimal(ledger["meta_overhead"]["calls"]) > 0
        eid = await enqueue(db, s, manual=True)
        frozen = (await db.one("SELECT manifest FROM experiments WHERE id=%s", eid))["manifest"]
        assert frozen["improver_id"] == first["active"]
        assert frozen["improver"] == y["manifest"]["incumbent"]
        with pytest.raises(Invalid, match="not_ancestor"):
            await rollback_improver(db, sid, second["challenger"])
        await rollback_improver(db, sid, first["incumbent"])
        assert (await db.one("SELECT active FROM meta_studies WHERE scope=%s", sid))[
            "active"
        ] == first["incumbent"]
        assert (await db.scope(s["owner"]))["active"] == s["active"]
        with pytest.raises(Invalid, match="not_ancestor"):
            await db.rollback(sid, y["steps"]["proposal:adaptive"]["version"])
        await db.execute("UPDATE experiments SET decision='cancelled' WHERE id=%s", eid)


async def test_tie_has_no_false_promotion_and_costs_are_exact():
    async with connect() as db:
        s = await db.scope(uid())
        r = await run_round(db, await prepare(db, s))
        assert r["decision"] == "no_change" and r["active"] == r["incumbent"]
        assert r["paired"] == dict(n=8, before=7, after=7, wins=0, losses=0, delta="0")
        assert statistics([r])["interpretation"] == "tie"
        assert statistics([r])["fixed"]["usd_per_accepted"] is None
        for k, v in {
            "fixed": "0.18",
            "adaptive": "0.20",
            "meta_overhead": "0.02",
            "total": "0.38",
        }.items():
            r["ledger"][k]["usd"] = v
        report = statistics([r])
        assert report["cumulative_paid_usd"] == "0.38"
        assert report["meta_usd"] == "0.02"
        assert report["adaptive"]["completion_gain_per_usd"] == "5/4"
        assert Fraction(report["fixed"]["usd_per_accepted"]) == Fraction("0.18")
        assert report["optimizer"]["usd_per_accepted"] is None


@pytest.mark.parametrize("mode", ["foreign", "invalid_holdout", "stale"])
async def test_unsafe_promotion_blocked(mode):
    async with connect() as db:
        s = await db.scope(uid())
        eid = await prepare(db, s, True)
        seed = (await db.one("SELECT seed FROM meta_studies WHERE scope=%s", s["id"]))["seed"]

        class Broken(MetaFixture):
            async def request(self, role, p):
                data = self.respond(role, p)
                if p.get("target") == "self":
                    if mode == "foreign":
                        data["evidence_trace_ids"] = [uid()]
                    if mode == "stale":
                        await rollback_improver(db, s["id"], seed)
                if (
                    mode == "invalid_holdout"
                    and role == "judge"
                    and transfer_fixture()[0].opening_message in str(p)
                ):
                    data["first"]["consistent"] = False
                return data, {}

        report = await run_round(db, eid, Broken(True))
        assert not report["complete"] and report["active"] == seed
        assert (
            report["error"]
            == dict(
                foreign="foreign_evidence",
                invalid_holdout="invalid_comparison",
                stale="baseline_changed",
            )[mode]
        )
        assert statistics([report])["interpretation"] == "incomplete"


async def test_cannot_borrow_other_arm_budget(monkeypatch):
    monkeypatch.setenv("CYCLE_CALLS", "2")
    async with connect() as db:
        s = await db.scope(uid())
        eid = await prepare(db, s)
        m = MetaMeter(db, MetaFixture(), profile(False), eid, s["id"])
        m.stage = "mutation"
        await m.reserve("reflect", 0)
        m.stage = "challenger"
        with pytest.raises(Invalid, match="matched_budget_exhausted"):
            await m.reserve("support", 0)
        assert (await db.one("SELECT count(*) n FROM calls WHERE run=%s", eid))["n"] == 1
        m.stage = "fixed"
        await m.reserve("support", 0)
        result = await run_round(db, eid)
        assert result["decision"] == "insufficient"
        assert result["ledger"]["total"]["pending"] == "2"
        assert statistics([result])["optimizer"]["unresolved_cost"]


async def test_interrupted_mutation_resumes_without_replaying_completed_proposal():
    class Stop(MetaFixture):
        async def request(self, role, p):
            if p.get("target") == "self":
                raise RuntimeError("interrupt")
            return await super().request(role, p)

    async with connect() as db:
        s = await db.scope(uid())
        eid = await prepare(db, s, True)
        with pytest.raises(RuntimeError, match="interrupt"):
            await run_round(db, eid, Stop(True))
        assert (await study_report(db, s["id"]))["metrics"]["excluded"] == 1
        assert await prepare(db, s, True) == eid
        r = await run_round(db, eid)
        assert r["decision"] == "insufficient" and r["error"] == "pending_or_expired"
        assert r["ledger"]["total"]["pending"] == "1"
        count = await db.one(
            "SELECT count(*) n FROM calls WHERE run=%s AND research_stage='shared' AND role='reflect'",
            eid,
        )
        assert count["n"] == 1


async def test_private_panels_are_disjoint():
    def cases():
        return [
            corpus()[0].model_copy(
                update=dict(
                    id=uid(),
                    group_id=uid(),
                    opening_message=uid(),
                    origin="synthetic",
                    split="fresh",
                )
            )
            for _ in range(8)
        ]

    async with connect() as db:
        left = cases()
        with pytest.raises(Invalid, match="split_overlap"):
            await seal_pair(db, left, left)
        with pytest.raises(Invalid, match="requires_two"):
            await seal_pair(db, left, cases()[:-1])
        with pytest.raises(Invalid, match="unmatched_groups"):
            compare_scores([True], [])
        with pytest.raises(Invalid, match="paid_disabled"):
            await prepare(db, await db.scope(uid(), "live"))


@pytest.mark.parametrize("outcome", ["tie", "regression"])
async def test_candidate_must_beat_current_after_support_gate(outcome):
    class Alternate(MetaFixture):
        def respond(self, role, p):
            data = super().respond(role, p)
            if role == "reflect" and p.get("target") == "support" and p["strategy"]["memory"]:
                if outcome == "tie":
                    data["rule"]["guard"] = "before_draft"
                else:
                    data["rule"] = dict(
                        condition="always", behavior="clarify_purpose", guard="none"
                    )
            return data

    async with connect() as db:
        s = await db.scope(uid())
        r = await run_round(db, await prepare(db, s), Alternate())
        assert r["active"] == r["incumbent"] != r["challenger"]
        if outcome == "tie":
            study = await study_report(db, s["id"])
            result = study["rounds"][0]["steps"]["selection"]
            assert result["challenger"]["decision"] == "promote"
            assert result["decision"] == "no_change" and result["reason"] == "no_paired_gain"
            # All eight transfer groups are still required after an expensive selection.
            assert r["decision"] == "insufficient" and r["error"] == "matched_budget_exhausted"
            assert Decimal(r["ledger"]["adaptive"]["calls"]) == 150
            assert not r["complete"] and study["metrics"]["excluded"] == 1
        else:
            assert r["complete"]
            assert r["decision"] == "reject" and r["selection"]["challenger"]["regressed"]
            assert statistics([r])["optimizer"]["regression_rate"] == "1"
