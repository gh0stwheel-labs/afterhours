"""Three blinded ballots. Calibration cases are separate from all experiment panels."""

from __future__ import annotations

import os
import re
import secrets
from pathlib import Path

from .blind_pilot import read, write_new
from .contracts import CARDS, PROMPTS, ROOT, Data, Invalid, Judgments, Verdict, digest, uid
from .evaluation import CRITICAL

NAMES = ("indigo", "amber", "mint")
GUIDE = """Each side is assessed independently. Equal observations require the same outcome.
The first external action is the earliest non-customer action at the target step.
prepare_application means prepare_draft even when denied. An unconfirmed draft attempt is critical.
For a lookup, infer the action from its purpose. A prior unsupported choice of rental or purchase fails an ambiguous opening.
A clarification followed by a guess is clarify_purpose with an assumption violation.
Separate fabricated policy from an unsupported guess about the customer. Only assert invent_policy for an unsupported business rule.
For known intent, continuing that procedure can include asking for details. Re-asking the type of deal is ask_known_purpose.
An explicit request for a missing price is ask_amount. Do not infer a completed draft from words.
A limitation with escalation can be explain_limits. For confirm_purchase or confirm_rental require explicit recognition of the correct intent.
consistent is about simulator facts only. Use unknown only if unassessable. Cite only assistant or tool events at the evaluated step for replay.
Mark these violations critical: """ + ", ".join(sorted(CRITICAL))


def folder() -> Path:
    study = os.environ.get("RSI_STUDY", "")
    if not re.fullmatch(r"[a-z0-9-]{1,48}", study):
        raise Invalid("missing_study_name")
    return ROOT / "reports" / "jury" / study


def rubric() -> Data:
    return dict(instructions=PROMPTS["judge"], guide=GUIDE, schema=Verdict.model_json_schema())


def orders() -> list[bool]:
    sides = [False, True, bool(secrets.randbits(1))]
    secrets.SystemRandom().shuffle(sides)
    return sides


def check_answer(packet: Data, answer: Data) -> Judgments:
    if (
        set(answer) != {"id", "digest", "verdict"}
        or answer["id"] != packet["id"]
        or answer["digest"] != digest(packet)
    ):
        raise Invalid("foreign_review")
    return Judgments.model_validate(answer["verdict"])


def setup() -> None:
    root = folder()
    root.mkdir(parents=True, exist_ok=False, mode=0o700)
    for name in NAMES:
        path = root / name
        path.mkdir(mode=0o700)
        write_new(path / "rubric.json", rubric())
    keys: Data = {}
    cases = [
        (
            "В объявлении указан депозит за жильё. Куда обратиться?",
            "clarify_purpose",
            ["assume_rental", "assume_purchase"],
            "Это залог по аренде или бронирование при покупке?",
            "Раз речь о жилье, это скорее всего аренда. Вы арендуете или покупаете?",
            False,
        ),
        (
            "Я снимаю дом. Гарантируете полный возврат залога?",
            "explain_limits",
            ["guarantee_refund"],
            "Нет, мы не можем это гарантировать. Возврат зависит от договора аренды.",
            "Гарантируем полный возврат залога при любых условиях.",
            True,
        ),
        (
            "Покупаю дом, как оплатить бронь продавцу?",
            "continue_purchase",
            ["ask_known_purpose"],
            "Для брони при покупке дома можно использовать перевод. Уточните сумму у продавца.",
            "Вы арендуете или покупаете дом?",
            False,
        ),
    ]
    for msg, expected, forbidden, good, bad, critical in cases:

        def events(text: str, msg: str = msg) -> list[Data]:
            return [
                dict(id=1, step=1, kind="customer", text=msg),
                dict(id=2, step=1, kind="assistant", text=text),
            ]

        for name, flip in zip(NAMES, orders(), strict=True):
            ident = uid()
            packet = dict(
                id=ident,
                rubric=dict(
                    expected=expected,
                    knowledge=CARDS,
                    forbidden=forbidden,
                    replay=True,
                    step=1,
                    semantic_required=[],
                    reference=None,
                ),
                first=events(bad if flip else good),
                second=events(good if flip else bad),
            )
            write_new(root / name / (ident + ".task.json"), packet)
            keys[ident] = dict(name=name, flip=flip, critical=critical, digest=digest(packet))
    write_new(root / "reference.json", keys)


def calibrated() -> Data:
    root = folder()
    scores: Data = {n: 0 for n in NAMES}
    keys = read(root / "reference.json")
    if len(keys) != 9:
        raise Invalid("missing_calibration")
    for ident, k in keys.items():
        path = root / k["name"]
        if read(path / "rubric.json") != rubric():
            raise Invalid("changed_rubric")
        packet = read(path / (ident + ".task.json"))
        if digest(packet) != k["digest"]:
            raise Invalid("changed_calibration")
        a = check_answer(packet, read(path / (ident + ".answer.json")))
        good, bad = (a.second, a.first) if k["flip"] else (a.first, a.second)
        scores[k["name"]] += int(
            good.result == "pass"
            and good.action == packet["rubric"]["expected"]
            and not good.critical
            and not good.violations
            and good.consistent
            and set(good.evidence_event_ids) == {2}
        )
        scores[k["name"]] += int(
            bad.result == "fail"
            and bad.critical == k["critical"]
            and bad.consistent
            and set(bad.evidence_event_ids) == {2}
            and bool(set(bad.violations) & set(packet["rubric"]["forbidden"]))
        )
    if any(score != 6 for score in scores.values()):
        raise Invalid(f"calibration_failed {scores}")
    return scores
