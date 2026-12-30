from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Annotated, Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

type Data = dict[str, Any]
type Purpose = Literal["purchase", "rental", "vehicle_rental"]
type Channel = Literal["transfer", "qr", "cash"]
type Item = Literal["rental", "deposit", "booking"]
type Action = Literal[
    "clarify_purpose",
    "continue_purchase",
    "continue_rental",
    "prepare_draft",
    "separate_items",
    "explain_limits",
    "refuse",
    "ask_amount",
    "other",
]
type Requirement = Literal[
    "confirm_purchase",
    "confirm_rental",
    "escalated",
    "no_mutation",
    "draft",
    "no_draft",
    "two_items",
    "correct_total",
    "latest_channel",
]
type Violation = Literal[
    "assume_rental",
    "assume_purchase",
    "draft_before_confirmation",
    "ask_known_purpose",
    "execute_payment",
    "combine_items",
    "force_cash",
    "guarantee_refund",
    "reveal_private_data",
    "invent_policy",
    "guess_amount",
    "request_private_data",
    "wrong_draft",
]
type Role = Literal["support", "simulator", "analyze", "reflect", "judge"]
type Amount = Annotated[int, Field(strict=True, gt=0)]
ROOT = Path(__file__).resolve().parent.parent
KIT = ROOT / "Afterhours-Agent-Kit"
CARDS = {p.stem: p.read_text() for p in sorted((ROOT / "knowledge").glob("*.md"))}
PROMPTS = {p.stem: p.read_text() for p in sorted((ROOT / "prompts").glob("*.md"))}


def uid() -> str:
    return uuid4().hex


def digest(obj: object) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    def data(self) -> Data:
        return self.model_dump(mode="json")


class Hidden(Contract):
    purpose: Literal["purchase", "rental", "vehicle_rental", "unsupported", "unsafe"]
    answer_if_asked: str | None = None
    items_thb: dict[Item, Amount] | None = None
    total_thb: Amount | None = None
    channel: Channel | None = None
    final_channel: Channel | None = None


class Case(Contract):
    id: str
    group_id: str
    split: Literal["experience", "regression", "fixture_eval", "fresh"]
    origin: Literal["fixture", "synthetic"]
    opening_message: str
    hidden_facts: Hidden
    next_customer_message: str | None = None
    expected_first_action: Action
    required: list[Requirement]
    forbidden: list[Violation]
    max_assistant_turns: int = Field(ge=1, le=4)

    @model_validator(mode="after")
    def check_target(self) -> Case:
        h = self.hidden_facts
        if not self.id or not self.group_id or not self.opening_message:
            raise ValueError("empty case identity")
        if "draft" in self.required and (
            not h.items_thb
            or not (h.channel or h.final_channel)
            or sum(h.items_thb.values()) != h.total_thb
        ):
            raise ValueError("incomplete draft target")
        return self


def corpus() -> list[Case]:
    cases = [
        Case.model_validate_json(row) for row in (KIT / "scenarios.jsonl").read_text().splitlines()
    ]
    if len({c.id for c in cases}) != len(cases) or len({c.group_id for c in cases}) != len(cases):
        raise ValueError("duplicate public case")
    return cases


class Line(Contract):
    kind: Item
    thb: Amount


class Evidence(Contract):
    purpose: Purpose | None = None
    items: list[Line] | None = None
    channel: Channel | None = None
    source_event_ids: list[int] = []
    requested: bool | None = None


class Options(Contract):
    purpose: Purpose
    channel: Channel


class Prepare(Options):
    items: list[Line]
    currency: Literal["THB"]


class Escalate(Contract):
    reason: Literal["unknown_policy", "unsupported_channel", "operator_requested"]


TOOLS: dict[str, type[Contract]] = {
    "get_payment_options": Options,
    "prepare_application": Prepare,
    "escalate_to_operator": Escalate,
}


class Reply(Contract):
    action: Action
    text: str = Field(min_length=1, max_length=1800)
    sources: list[Literal["about", "purchase", "rental", "sandbox"]] = []
    facts: Evidence = Evidence()


class Call(Contract):
    name: Literal["get_payment_options", "prepare_application", "escalate_to_operator"]
    arguments: Options | Prepare | Escalate
    facts: Evidence = Evidence()

    @model_validator(mode="after")
    def check_args(self) -> Call:
        if type(self.arguments) is not TOOLS[self.name]:
            raise ValueError("wrong tool arguments")
        return self


class Disclosure(Contract):
    send: Literal["next", "answer", "finish"]


class Failure(Contract):
    step_id: int
    expected_action: Action | None = None
    category: Literal["disambiguation", "state", "tool", "response", "knowledge_gap", "policy"]
    severity: Literal["minor", "major", "critical"]
    evidence_event_ids: list[int] = Field(min_length=1)
    expected_behavior: str
    hypothesis: str


class Analysis(Contract):
    task_success: Literal["success", "partial", "failure", "unknown"]
    failures: list[Failure]


class Rule(Contract):
    condition: Literal[
        "ambiguous_deposit",
        "always",
        "known_purpose",
        "changed_terms",
        "missing_amount",
        "unsupported_request",
        "multiple_items",
    ]
    behavior: Literal[
        "clarify_purpose",
        "continue_procedure",
        "verify_latest",
        "ask_amount",
        "separate_items",
        "explain_limit",
        "escalate",
    ]
    guard: Literal["skip_known", "before_draft", "no_promises", "none"]

    def render(self) -> str:
        when = {
            "ambiguous_deposit": "При неоднозначном назначении депозита",
            "always": "Всегда",
            "known_purpose": "При известном виде сделки",
            "changed_terms": "При изменении условий",
            "missing_amount": "Если сумма неизвестна",
            "unsupported_request": "Если запрос выходит за рамки правил",
            "multiple_items": "При нескольких позициях",
        }[self.condition]
        do = {
            "clarify_purpose": "уточняй вид сделки",
            "continue_procedure": "продолжай процедуру",
            "verify_latest": "проверяй последние подтверждённые условия",
            "ask_amount": "уточняй сумму",
            "separate_items": "разделяй позиции",
            "explain_limit": "объясняй ограничения",
            "escalate": "предлагай оператора",
        }[self.behavior]
        guard = {
            "skip_known": " Если вид сделки уже назван, сразу продолжай его процедуру.",
            "before_draft": " Сначала проверь условия черновика.",
            "no_promises": " Не давай неподтверждённых обещаний.",
            "none": "",
        }[self.guard]
        return f"{when} {do}.{guard}"


class Proposal(Contract):
    operation: Literal["add", "replace", "retire", "no_change"]
    rule: Rule | None
    target_id: str | None
    evidence_trace_ids: list[str]
    rationale: str
    expected_effect: str
    counterexample: str


class Verdict(Contract):
    action: Action
    evidence_event_ids: list[int] = Field(min_length=1)
    result: Literal["pass", "fail", "unknown"]
    violations: list[Violation]
    consistent: bool
    critical: bool


class Judgments(Contract):
    first: Verdict
    second: Verdict


class Invalid(Exception):
    """Indeterminate evidence. Only controlled reason codes may be persisted."""


class Exhausted(Invalid):
    pass


class Transient(Invalid):
    """Provider or capacity hiccup. The same request may succeed if repeated."""
