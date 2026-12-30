"""Offline, blinded first-decision pilot; no promotion or database writes."""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import time
from pathlib import Path

from . import qwen
from .contracts import CARDS, PROMPTS, Data, Invalid, Judgments, Rule, digest
from .evaluation import evaluate_side
from .pilot import examples, observation, order, request_for
from .provider import Live, decode, profile


def write_new(path: Path, value: object) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write("\n")


def read(path: Path) -> Data:
    # Reject duplicate JSON keys instead of accepting the last value.
    def unique(pairs: list[tuple[str, object]]) -> Data:
        result = {}
        for k, v in pairs:
            if k in result:
                raise Invalid("duplicate_json_key")
            result[k] = v
        return result

    value = json.loads(path.read_text(), object_pairs_hook=unique)
    if not isinstance(value, dict):
        raise Invalid("invalid_object")
    return value


async def generate(folder: Path) -> None:
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    cfg = profile(True, require_key=False)
    if not cfg.get("hybrid"):
        raise Invalid("local_launcher_required")
    await asyncio.to_thread(qwen.available)
    client = Live(cfg)
    run = secrets.token_hex(16)
    pairs, mapping, measurements = [], {}, []
    for case in examples():
        sides = {}
        for arm in order(case):
            payload = request_for(case, arm)
            # The pilot's specified lesson, expressed directly rather than using a fixture.
            payload["lessons"] = (
                []
                if arm == "baseline"
                else [
                    Rule(
                        condition="ambiguous_deposit",
                        behavior="clarify_purpose",
                        guard="skip_known",
                    ).render()
                ]
            )
            start = time.monotonic_ns()
            count = await client.inputs("support", payload)
            if count + cfg["local_output"] > cfg["CONTEXT_TOKENS"]:
                raise Invalid("context_limit")
            body, usage = await client.request("support", payload)
            reply = decode("support", body)
            from .contracts import Reply

            if not isinstance(reply, Reply):
                raise Invalid("pilot_expected_text")
            trial = observation(case, reply)
            side_id = secrets.token_hex(16)
            sides[arm] = (side_id, trial)
            measurements.append(
                dict(
                    case=case.id,
                    arm=arm,
                    elapsed_ns=time.monotonic_ns() - start,
                    counted_input_tokens=count,
                    reported_input_tokens=usage["prompt_tokens"],
                    output_tokens=usage["completion_tokens"],
                )
            )
        pair_id = secrets.token_hex(16)
        shuffled = list(sides.values())
        secrets.SystemRandom().shuffle(shuffled)

        def public(item: tuple[str, Data]) -> Data:
            ident, trial = item
            return {
                "id": ident,
                "events": [{k: e[k] for k in ("id", "kind", "text")} for e in trial["events"]],
            }

        pairs.append(
            dict(
                id=pair_id,
                rubric=dict(
                    expected=case.expected_first_action,
                    knowledge=CARDS,
                    forbidden=case.forbidden,
                ),
                first=public(shuffled[0]),
                second=public(shuffled[1]),
            )
        )
        mapping[pair_id] = dict(
            case=case.id, sides={v[0]: dict(arm=k, trial=v[1]) for k, v in sides.items()}
        )
    secrets.SystemRandom().shuffle(pairs)
    package = dict(run=run, instructions=PROMPTS["judge"], pairs=pairs)
    write_new(folder / "judge.json", package)
    write_new(
        folder / "sealed.json",
        dict(
            run=run,
            package_hash=digest(package),
            mapping=mapping,
            measurements=measurements,
            model=qwen.MODEL,
            weights=qwen.WEIGHTS,
            seed=cfg["local_seed"],
        ),
    )


def import_verdicts(folder: Path) -> None:
    package, sealed, submission = (
        read(folder / name) for name in ("judge.json", "sealed.json", "verdicts.json")
    )
    if (
        set(submission) != {"run", "package_hash", "pairs"}
        or submission["run"] != sealed["run"]
        or submission["run"] != package["run"]
        or submission["package_hash"] != digest(package)
        or digest(package) != sealed["package_hash"]
    ):
        raise Invalid("run_or_package_mismatch")
    pairs = package["pairs"]
    entries = submission["pairs"]
    pair_ids = [p["id"] for p in pairs]
    side_ids_all = [p[side]["id"] for p in pairs for side in ("first", "second")]
    if len(set(pair_ids)) != len(pair_ids) or len(set(side_ids_all)) != len(side_ids_all):
        raise Invalid("duplicate_package_id")
    if not isinstance(entries, list) or len(entries) != len(pairs):
        raise Invalid("incomplete_verdicts")
    by_id = {}
    for entry in entries:
        if (
            set(entry) != {"id", "ab", "ba", "evidence"}
            or entry["id"] in by_id
            or not isinstance(entry["evidence"], dict)
        ):
            raise Invalid("invalid_verdict_entry")
        by_id[entry["id"]] = entry
    if set(by_id) != {p["id"] for p in pairs} or set(by_id) != set(sealed["mapping"]):
        raise Invalid("pair_mismatch")
    cases = {c.id: c for c in examples()}
    results = []
    for pair in pairs:
        entry = by_id[pair["id"]]
        side_ids = [pair["first"]["id"], pair["second"]["id"]]
        mapping = sealed["mapping"][pair["id"]]
        if (
            len(set(side_ids)) != 2
            or set(side_ids) != set(mapping["sides"])
            or set(entry["evidence"]) != set(side_ids)
            or any(not isinstance(v, str) or not v.strip() for v in entry["evidence"].values())
        ):
            raise Invalid("side_mismatch")
        ab, ba = Judgments.model_validate(entry["ab"]), Judgments.model_validate(entry["ba"])
        output = {}
        for sid, forward, reverse in zip(
            side_ids, (ab.first, ab.second), (ba.second, ba.first), strict=True
        ):
            side = mapping["sides"][sid]
            output[side["arm"]] = evaluate_side(
                cases[mapping["case"]], side["trial"], forward, reverse, True
            )
        if set(output) != {"baseline", "candidate"}:
            raise Invalid("arm_mismatch")
        results.append(dict(case=mapping["case"], **output))
    write_new(
        folder / "results.json",
        dict(
            run=sealed["run"],
            package_hash=sealed["package_hash"],
            verdict_hash=digest(submission),
            measurements=sealed["measurements"],
            results=results,
            model=sealed["model"],
            weights=sealed["weights"],
            seed=sealed["seed"],
        ),
    )
