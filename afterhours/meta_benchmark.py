"""Paired optimizer trials. Only the evaluator can read the two private panels."""

from __future__ import annotations

import asyncio
from typing import cast

from psycopg.types.json import Jsonb as J

from .contracts import Case, Data, Invalid, Proposal, corpus, digest, uid
from .db import DB, connect
from .evaluation import aggregate, compare, verify_splits
from .experiment import candidate, diagnose, phase, trajectory, unpack
from .fresh import seal
from .improver import Improver, SelfEdit, Strategy
from .meta_fixture import transfer_fixture
from .meta_metrics import MetaMeter, compare_scores


async def seal_pair(db: DB, selection: list[Case], holdout: list[Case]) -> str:
    if any(
        len(group) != 8
        or len({c.group_id for c in group}) != 8
        or len({c.opening_message for c in group}) != 8
        for group in (selection, holdout)
    ):
        raise Invalid("requires_two_eight_group_panels")
    verify_splits(selection, holdout)
    key = uid()
    async with db.conn.transaction():
        first = await seal(db, selection)
        second = await seal(db, holdout)
        # Reserve these panels outside the queue for ordinary support experiments.
        await db.execute(
            "UPDATE panels SET experiment='meta:'||id WHERE id IN (%s,%s)", first, second
        )
        await db.execute(
            "INSERT INTO meta_panels(id,selection,holdout) VALUES(%s,%s,%s)", key, first, second
        )
    return key


async def panels(db: DB, eid: str, live: bool) -> tuple[list[Case], list[Case]]:
    if not live:
        return [c for c in corpus() if c.split == "fixture_eval"], transfer_fixture()
    row = await db.one(
        """SELECT a.cases selection,b.cases holdout FROM meta_panels p
        JOIN panels a ON a.id=p.selection JOIN panels b ON b.id=p.holdout WHERE p.experiment=%s""",
        eid,
    )
    if not row:
        raise Invalid("meta_panel_required")
    selection = [Case.model_validate(c) for c in row["selection"]]
    holdout = [Case.model_validate(c) for c in row["holdout"]]
    verify_splits(corpus() + selection, holdout)
    return selection, holdout


class Benchmark:
    def __init__(self, m: MetaMeter, job: Data, selection: list[Case], holdout: list[Case]):
        self.m = m
        self.db = m.db
        self.job = job
        self.base = str(job["baseline"])
        self.experience: list[tuple[Case, Data]] = []
        self.regression = [c for c in corpus() if c.split == "regression"]
        self.selection = selection
        self.holdout = holdout
        self.reference: dict[str, bool] = {}
        self.fixed = Strategy.model_validate(job["manifest"]["fixed"]["strategy"])
        self.current = Strategy.model_validate(job["manifest"]["incumbent"]["strategy"])

    async def save(self, key: str, result: Data) -> Data:
        await self.db.execute("INSERT INTO meta_steps VALUES(%s,%s,%s)", self.m.run, key, J(result))
        return result

    async def get(self, key: str) -> Data:
        row = await self.db.one(
            "SELECT result FROM meta_steps WHERE experiment=%s AND step=%s", self.m.run, key
        )
        return cast(Data, row.get("result", {}))

    async def propose(self, arm: str, improver: Improver) -> Data:
        key = "proposal:" + arm
        old = await self.get(key)
        if old:
            return old
        self.m.stage = arm
        findings = []
        first_failure = {}
        for c, row in self.experience:
            step = f"diagnosis:{arm}:{c.id}"
            analysis = await self.get(step)
            if not analysis:
                analysis = await self.save(step, await diagnose(self.m, c, row, improver))
            findings.extend(analysis["failures"])
            for failure in analysis["failures"]:
                first_failure[failure["trace_id"]] = analysis["failures"][0]
        plan: Data = dict(
            policy=improver.policy.snapshot(),
            findings=findings,
            proposal=None,
            version=self.base,
            content=self.job["manifest"]["support_hash"],
        )
        if not findings or any(f["category"] == "knowledge_gap" for f in findings):
            return await self.save(key, plan)
        edit = cast(
            Proposal,
            await improver.propose(
                self.m, "support", findings, await self.db.memory(self.m.sid, self.base)
            ),
        )
        plan["proposal"] = edit.data()
        async with self.db.conn.transaction():
            if edit.operation != "no_change":
                version = await candidate(self.db, self.job, edit, findings, sandbox=True)
                plan["version"] = version
                memory = await self.db.memory(self.m.sid, version)
                plan["content"] = digest([lesson["content"] for lesson in memory])
                plan["source"] = first_failure[edit.evidence_trace_ids[0]]
            return await self.save(key, plan)

    async def mutate(self, improver: Improver, inc: Data) -> Data:
        old = await self.get("mutation")
        if old:
            return old
        if not inc["findings"] or inc["proposal"] is None:
            return await self.save("mutation", dict(reason="no_actionable_experience"))
        self.m.stage = "mutation"
        change = cast(
            SelfEdit,
            await improver.propose(
                self.m,
                "self",
                inc["findings"],
                await self.db.memory(self.m.sid, self.base),
                Proposal.model_validate(inc["proposal"]),
            ),
        )
        record: Data = dict(parent=self.job["manifest"]["incumbent_id"], edit=change.data())
        if change.strategy is None or change.strategy == improver.policy:
            return await self.save("mutation", dict(record, reason="no_change"))
        record.update(version=uid(), snapshot=change.strategy.snapshot())
        async with self.db.conn.transaction():
            await self.db.execute(
                """INSERT INTO improvers(id,scope,parent,strategy,hash,experiment)
                VALUES(%s,%s,%s,%s,%s,%s)""",
                record["version"],
                self.m.sid,
                record["parent"],
                J(change.strategy.data()),
                record["snapshot"]["hash"],
                self.m.run,
            )
            await self.db.execute(
                "UPDATE meta_rounds SET challenger=%s WHERE experiment=%s",
                record["version"],
                self.m.run,
            )
            return await self.save("mutation", record)

    async def check(
        self, arm: str, stage: str, c: Case, version: str, replay: tuple[str, str] | None = None
    ) -> Data:
        key = f"{stage}:{arm}"
        previous = await self.db.one(
            "SELECT checks FROM pairs WHERE experiment=%s AND case_id=%s",
            self.m.run,
            key + "/" + c.id,
        )
        if previous:
            checks = previous["checks"]
        else:
            # Identical source trajectories are evaluated once and shared across treatments.
            self.m.stage = "shared" if arm != "challenger" else "challenger"
            a = await unpack(
                self.db, await trajectory(self.m, c, self.base, stage, "baseline", replay)
            )
            self.m.stage = arm
            b = (
                a
                if self.base == version
                else await unpack(self.db, await trajectory(self.m, c, version, stage, arm, replay))
            )
            checks = await compare(self.m, c, a, b, replay is not None)
            await self.db.execute(
                "INSERT INTO pairs VALUES(%s,%s,%s,%s,%s)",
                self.m.run,
                key + "/" + c.id,
                key,
                c.group_id,
                J(checks),
            )
        if checks["invalid"]:
            raise Invalid("invalid_comparison")
        reference = checks["baseline"]["pass"]
        reference_id = c.id if replay else c.group_id
        if self.reference.setdefault(stage + "/" + reference_id, reference) != reference or (
            self.base == version and reference != checks["candidate"]["pass"]
        ):
            raise Invalid("inconsistent_reference")
        return dict(stage=stage, group_id=c.group_id, checks=checks)

    async def assess(self, arm: str, plan: Data) -> Data:
        outcome: Data = dict(
            proposed=plan["version"] != self.base,
            decision="no_change",
            regressed=False,
            deployed=self.base,
            content=self.job["manifest"]["support_hash"],
        )
        if not outcome["proposed"]:
            return outcome
        source = plan["source"]
        trace = await self.db.one(
            """SELECT t.session_id,t.checkpoint,r.case_id FROM traces t JOIN trials r
            ON t.session_id=r.session_id WHERE t.id=%s AND r.experiment=%s AND r.stage='experience'""",
            source["trace_id"],
            self.m.run,
        )
        if not trace:
            raise Invalid("foreign_evidence")
        c = next(c for c, _ in self.experience if "experience/" + c.id == trace["case_id"])
        if source["step_id"] > 1:
            if not source["expected_action"]:
                raise Invalid("missing_step_rubric")
            c = c.model_copy(update={"expected_first_action": source["expected_action"]})
        # Include the source step in the shared baseline cache key.
        c = c.model_copy(update={"id": c.id + "@" + str(source["step_id"])})
        rows = [
            await self.check(
                arm, "replay", c, plan["version"], (trace["session_id"], trace["checkpoint"])
            )
        ]
        for stage, cases in (("regression", self.regression), ("evaluation", self.selection)):
            gate = aggregate(rows, len(self.regression), len(self.selection))
            if gate.replay != "fixed" or gate.critical or not gate.mandatory_ok:
                break
            for case in cases:
                r = await self.check(arm, stage, case, plan["version"])
                rows.append(r)
                if r["checks"]["critical"] or (
                    stage == "regression" and not r["checks"]["candidate"]["pass"]
                ):
                    break
        gate = aggregate(rows, len(self.regression), len(self.selection))
        decision, reason = gate.decision()
        outcome.update(
            decision=decision,
            reason=reason,
            gate=gate.metrics(),
            regressed=bool(gate.regressions or gate.losses or gate.critical),
        )
        if decision == "promote":
            outcome.update(
                deployed=plan["version"],
                content=plan["content"],
                results=[
                    r["checks"]["candidate"]["pass"] for r in rows if r["stage"] == "evaluation"
                ],
            )
        return outcome

    async def transfer(self, arm: str, outcome: Data) -> list[bool]:
        # Overlap GPT scoring with the next independent local trajectory.
        # Keep both judging orders within a pair serial and join before advancing.
        m = self.m
        if m.cfg.get("hybrid") and m.cfg["concurrency"] >= 2:
            scores = []
            async with connect() as db:
                other = Benchmark(
                    MetaMeter(db, m.provider, m.cfg, m.run, m.sid),
                    self.job,
                    self.selection,
                    self.holdout,
                )
                other.reference = self.reference
                for i in range(0, len(self.holdout), 2):
                    results = await asyncio.gather(
                        *(
                            worker.check(arm, "holdout", case, outcome["deployed"])
                            for worker, case in zip(
                                (self, other), self.holdout[i : i + 2], strict=False
                            )
                        ),
                        return_exceptions=True,
                    )
                    for result in results:
                        if isinstance(result, BaseException):
                            raise result
                        scores.append(result["checks"]["candidate"]["pass"])
            return scores
        return [
            (await self.check(arm, "holdout", c, outcome["deployed"]))["checks"]["candidate"][
                "pass"
            ]
            for c in self.holdout
        ]

    async def execute(self) -> Data:
        await phase(self.db, self.m.run, "meta_experience")
        self.m.stage = "shared"
        for c in corpus():
            if c.split == "experience":
                self.experience.append(
                    (c, await trajectory(self.m, c, self.base, "experience", "baseline"))
                )
        incumbent = Improver(self.current)
        same = self.fixed == self.current
        fixed = await self.propose(
            "shared" if same else "fixed", incumbent if same else Improver(self.fixed)
        )
        inc = fixed if same else await self.propose("adaptive", incumbent)
        # Freeze both control policies before generating the next optimizer.
        mutation = await self.mutate(incumbent, inc)
        new = None
        if "snapshot" in mutation:
            new = await self.propose(
                "challenger", Improver(Strategy.model_validate(mutation["snapshot"]["strategy"]))
            )
        await phase(self.db, self.m.run, "meta_selection")
        control = await self.assess("shared" if same else "fixed", fixed)
        current = control.copy() if same else await self.assess("adaptive", inc)
        selection: Data = dict(decision="no_change", reason=mutation.get("reason", "no_change"))
        if new:
            if new["content"] == inc["content"]:
                selection = dict(decision="no_change", reason="identical_support")
            else:
                challenger = await self.assess("challenger", new)
                selection = dict(
                    decision="reject",
                    reason=challenger.get("reason", "no_support_change"),
                    challenger=challenger,
                )
                if challenger["decision"] == "promote":
                    before = current.get("results") or [
                        self.reference["evaluation/" + c.group_id] for c in self.selection
                    ]
                    change = compare_scores(before, challenger["results"])
                    selection["paired"] = change
                    if (
                        change["wins"] >= 2
                        and not change["losses"]
                        and 10 * change["wins"] >= change["n"]
                    ):
                        selection.update(decision="promote", reason="downstream_gain")
                    else:
                        selection.update(decision="no_change", reason="no_paired_gain")
        if not await self.get("selection"):
            await self.save("selection", selection)
        # Only pre-existing policies enter this endpoint. The winner first enters next round.
        await phase(self.db, self.m.run, "meta_transfer")
        identical = control["content"] == current["content"]
        left = await self.transfer("shared" if identical else "fixed", control)
        right = left if identical else await self.transfer("adaptive", current)
        reference = [self.reference["holdout/" + c.group_id] for c in self.holdout]
        control["transfer"] = compare_scores(reference, left)
        current["transfer"] = compare_scores(reference, right)
        return dict(
            arms=dict(fixed=control, adaptive=current),
            paired=compare_scores(left, right),
            selection=selection,
            decision=selection["decision"],
            reason=selection["reason"],
            complete=True,
        )
