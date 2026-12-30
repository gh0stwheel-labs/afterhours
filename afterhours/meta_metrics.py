"""Exact paired arithmetic. Monetary measures are undefined for zero-cost fixtures."""

from __future__ import annotations

from decimal import Decimal
from fractions import Fraction

from .contracts import Data, Invalid, Role
from .db import DB
from .provider import Meter

ARMS = ("fixed", "adaptive")


class MetaMeter(Meter):
    stage = "shared"

    async def reserve(self, role: Role, input_size: int) -> str:
        # The existing reservation, access and daily checks run unchanged. A second check
        # can only veto the insert, inside the same database transaction.
        async with self.db.conn.transaction():
            cid = await super().reserve(role, input_size)
            await self.db.execute("UPDATE calls SET research_stage=%s WHERE id=%s", self.stage, cid)
            for row in await self.db.all(
                """WITH weights AS (
                SELECT c.tokens,c.usd,arm,
                CASE WHEN research_stage='shared' THEN 1
                WHEN (research_stage='fixed')=(arm='fixed') THEN 2 ELSE 0 END AS w
                FROM calls c CROSS JOIN (VALUES('fixed'),('adaptive')) a(arm) WHERE run=%s)
                SELECT arm,sum(w) calls,sum(w*tokens) tokens,sum(w*usd) usd FROM weights GROUP BY arm""",
                self.run,
            ):
                if (
                    row["calls"] > self.cfg["calls"]
                    or self.cfg["live"]
                    and (
                        row["tokens"] > self.cfg["CYCLE_TOKENS"]
                        or row["usd"] > Decimal(self.cfg["CYCLE_USD"])
                    )
                ):
                    raise Invalid("matched_budget_exhausted")
            return cid


async def ledger(db: DB, eid: str) -> Data:
    rows = await db.all(
        """SELECT research_stage stage,count(*) calls,
        coalesce(sum(usd) FILTER(WHERE measured),0)::text usd,
        coalesce(sum(usd) FILTER(WHERE NOT measured),0)::text pending_usd,
        coalesce(sum(tokens) FILTER(WHERE measured),0)::bigint tokens,
        count(*) FILTER(WHERE NOT measured) pending FROM calls WHERE run=%s
        GROUP BY research_stage ORDER BY research_stage""",
        eid,
    )

    def weighted(stages: tuple[str, ...], key: str, split: bool) -> str:
        return str(
            sum(
                (
                    Decimal(r[key]) * (Decimal("0.5") if split and r["stage"] == "shared" else 1)
                    for r in rows
                    if r["stage"] in stages
                ),
                Decimal(0),
            )
        )

    def block(*stages: str, split: bool = False) -> Data:
        return {
            key: weighted(stages, key, split)
            for key in ("calls", "tokens", "usd", "pending_usd", "pending")
        }

    return dict(
        stages=rows,
        total=block("shared", "fixed", "adaptive", "mutation", "challenger"),
        fixed=block("shared", "fixed", split=True),
        adaptive=block("shared", "adaptive", "mutation", "challenger", split=True),
        meta_overhead=block("mutation", "challenger"),
    )


def ratio(a: Fraction | int, b: Fraction | int) -> str | None:
    return str(Fraction(a, b)) if b else None


def compare_scores(left: list[bool], right: list[bool]) -> Data:
    if not left or len(left) != len(right):
        raise Invalid("unmatched_groups")
    wins = sum(b and not a for a, b in zip(left, right, strict=True))
    losses = sum(a and not b for a, b in zip(left, right, strict=True))
    return dict(
        n=len(left),
        before=sum(left),
        after=sum(right),
        wins=wins,
        losses=losses,
        delta=ratio(wins - losses, len(left)),
    )


def statistics(rounds: list[Data]) -> Data:
    valid = [r for r in rounds if r["complete"]]
    result: Data = dict(
        rounds=len(rounds),
        complete_rounds=len(valid),
        excluded=len(rounds) - len(valid),
        meta_usd=str(
            sum((Decimal(r["ledger"]["meta_overhead"]["usd"]) for r in rounds), Decimal(0))
        ),
        cumulative_paid_usd=str(
            sum((Decimal(r["ledger"]["total"]["usd"]) for r in rounds), Decimal(0))
        ),
    )
    for arm in ARMS:
        usd = sum((Decimal(r["ledger"][arm]["usd"]) for r in rounds), Decimal(0))
        pending = any(Decimal(r["ledger"][arm]["pending"]) for r in rounds)
        legs = [r["arms"][arm] for r in valid]
        hypotheses = sum(x["proposed"] for x in legs)
        accepted = sum(x["decision"] == "promote" for x in legs)
        regressed = sum(x["regressed"] for x in legs)
        gain = sum((Fraction(x["transfer"]["delta"]) for x in legs), Fraction())
        result[arm] = dict(
            usd=str(usd),
            unresolved_cost=pending,
            hypotheses=hypotheses,
            accepted=accepted,
            regressions=regressed,
            success_rate=ratio(accepted, hypotheses),
            regression_rate=ratio(regressed, hypotheses),
            completion_gain_per_iteration=ratio(gain, len(legs)),
            completion_gain_per_usd=None if pending else ratio(gain, Fraction(usd)),
            usd_per_accepted=None if pending or not usd else ratio(Fraction(usd), accepted),
            transfer_losses=sum(x["transfer"]["losses"] for x in legs),
            iteration_deltas=[x["transfer"]["delta"] for x in legs],
        )
    paired = sum((Fraction(r["paired"]["delta"]) for r in valid), Fraction())
    result["mean_paired_advantage"] = ratio(paired, len(valid))
    later = [Fraction(r["paired"]["delta"]) for r in valid if r["iteration"] > 1]
    result["after_initial_iteration"] = ratio(sum(later, Fraction()), len(later))
    result["paired_deltas"] = [r["paired"]["delta"] for r in valid]
    changes = [r for r in valid if r["challenger"]]
    accepted = sum(r["decision"] == "promote" for r in changes)
    failed = sum(
        bool(
            r["selection"].get("challenger", {}).get("regressed")
            or r["selection"].get("paired", {}).get("losses")
        )
        for r in changes
    )
    meta_spend = Fraction(result["meta_usd"])
    unresolved = any(Decimal(r["ledger"]["meta_overhead"]["pending"]) for r in rounds)
    result["optimizer"] = dict(
        hypotheses=len(changes),
        accepted=accepted,
        regressions=failed,
        success_rate=ratio(accepted, len(changes)),
        regression_rate=ratio(failed, len(changes)),
        unresolved_cost=unresolved,
        usd_per_accepted=ratio(meta_spend, accepted) if meta_spend and not unresolved else None,
    )
    result["interpretation"] = (
        "incomplete"
        if not rounds or len(valid) != len(rounds)
        else "positive_observed_delta"
        if paired > 0
        else "negative_observed_delta"
        if paired < 0
        else "tie"
    )
    return result
