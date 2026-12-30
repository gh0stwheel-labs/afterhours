"""Local llama.cpp transport. This module never receives the Judge credential."""

from __future__ import annotations

import http.client
import json
import os
import re
from copy import deepcopy
from typing import cast

from .contracts import Data, Invalid, Role

MODEL = "qwen3-4b-2507"
WEIGHTS = "4bbe1f2f8ebe69fad3be8e15d69f220b06448a9dd26f82d7d81cce88ebfc39fd"


def adapt(params: Data, role: Role, payload: Data) -> Data:
    if role == "judge":
        raise Invalid("judge_must_be_independent")
    system = params["messages"][0]
    if role == "support":
        schema = params.pop("response_format")["json_schema"]["schema"]
        # A single-decision pilot ends with a customer reply and cannot execute tools.
        if payload.get("reply_only"):
            params["tools"] = []
        params["tools"].append(
            dict(
                type="function",
                function=dict(
                    name="reply_to_customer",
                    description="Send the final customer-facing reply",
                    parameters=schema,
                    strict=True,
                ),
            )
        )
        params.setdefault("tool_choice", "required")
        system["content"] += (
            "\nChoose exactly one function. For a reply or clarification, call reply_to_customer. Keep facts absent unless the customer explicitly stated them. Keep all answers concise."
            '\nThe empty update is {"purpose":null,"items":null,"channel":null,"source_event_ids":[],"requested":null}. Start from this object. Write only explicitly confirmed changes. A question is not a transaction request. Ask for missing context before giving channel instructions.'
        )
        ids = [e["id"] for e in payload["events"] if e["kind"] == "customer"]
        system["content"] += (
            f" Cite customer source_event_ids from {ids} only, even for an empty update. Never cite a tool. After a tool result, respond to the customer without repeating a call."
        )
        for tool in params["tools"]:
            evidence = tool["function"]["parameters"]["$defs"]["Evidence"]["properties"]
            evidence["source_event_ids"].update(
                minItems=1, maxItems=len(ids), items={"type": "integer", "enum": ids}
            )
        # confirm() accepts only numbers explicitly present in customer events.
        if not any(
            re.search(r"\d", e["text"]) for e in payload["events"] if e["kind"] == "customer"
        ):
            for tool in params["tools"]:
                tool["function"]["parameters"]["$defs"]["Evidence"]["properties"]["items"] = {
                    "type": "null"
                }
    if role == "simulator":
        allowed = (
            ["next"]
            if payload.get("next")
            else ["answer", "finish"]
            if payload.get("answer")
            else ["finish"]
        )
        params["response_format"]["json_schema"]["schema"]["properties"]["send"]["enum"] = allowed
    if role == "analyze":
        system["content"] += (
            "\nReturn a single JSON object. Group errors by assistant step. Report each failed step once. "
            "step_id is the step field of the cited assistant event. Its id belongs in evidence_event_ids only. "
            "Category definitions: disambiguation = failure to resolve user intent; state = ignored known facts; "
            "tool = inappropriate tool use; response = unclear or irrelevant wording; policy = violated a stated rule; "
            "knowledge_gap = required business information is missing from all knowledge cards. "
            "An unknown customer preference is different from missing company policy. "
            "Return failures=[] if no concrete failure is supported. Keep each explanation under 80 characters."
        )
        steps = {e["step"] for e in payload["events"] if e["kind"] == "assistant"}
        schema = params["response_format"]["json_schema"]["schema"]
        schema["properties"]["failures"]["maxItems"] = len(steps)
        if steps:
            variants = []
            for step in sorted(steps):
                variant = deepcopy(schema["$defs"]["Failure"])
                failure = variant["properties"]
                failure["step_id"]["enum"] = [step]
                ids = [
                    e["id"]
                    for e in payload["events"]
                    if e["kind"] in ("assistant", "tool") and e["step"] == step
                ]
                failure["evidence_event_ids"]["items"]["enum"] = ids
                failure["evidence_event_ids"]["maxItems"] = len(ids)
                for field in ("expected_behavior", "hypothesis"):
                    failure[field].update(minLength=1, maxLength=90)
                variants.append(variant)
            schema["properties"]["failures"]["items"] = {"anyOf": variants}
    if role == "reflect":
        if payload.get("failures"):
            props = params["response_format"]["json_schema"]["schema"]["properties"]
            for field in ("rationale", "expected_effect", "counterexample"):
                props[field].update(minLength=1, maxLength=120)
            refs = props["evidence_trace_ids"]
            refs["items"]["enum"] = sorted({f["trace_id"] for f in payload["failures"]})
            refs["maxItems"] = len(refs["items"]["enum"])
            if "target_id" in props and not payload.get("lessons"):
                props["target_id"] = {"type": "null"}
                props["operation"]["enum"] = ["add", "no_change"]
            if "rule" in props:
                rule = params["response_format"]["json_schema"]["schema"]["$defs"]["Rule"]
                system["content"] += (
                    "\nUse add with a non-null rule for a supported new intervention, or no_change and null if none is justified. Available rule fields: "
                    + json.dumps({name: p["enum"] for name, p in rule["properties"].items()})
                )
            else:
                system["content"] += (
                    "\nFocus on the optimizer itself. Choose the smallest justified strategy change from the vocabulary, or null. Never duplicate entries in any list."
                )
        system["content"] += (
            "\nKeep each explanation under 100 characters. Use target_id=null for add or no_change. Copy only supplied trace IDs exactly. Cite the trace ID supporting a proposed edit."
        )
    return params


def fetch(path: str, payload: Data | None = None) -> Data:
    token = os.getenv("QWEN_SESSION")
    if not token:
        raise Invalid("local_launcher_required")
    connection = http.client.HTTPConnection("host.docker.internal", 18437, timeout=60)
    try:
        connection.request(
            "POST" if payload else "GET",
            path,
            body=json.dumps(payload, ensure_ascii=False).encode() if payload else None,
            headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
        )
        response = connection.getresponse()
        if response.status != 200:
            raise Invalid(f"local_http_{response.status}")
        return cast(Data, json.loads(response.read()))
    except (ValueError, http.client.HTTPException) as exc:
        raise Invalid("local_protocol_error") from exc
    finally:
        connection.close()


def available() -> None:
    if [m["id"] for m in fetch("/v1/models")["data"]] != [MODEL]:
        raise Invalid("local_model_mismatch")


def inputs(params: Data) -> int:
    prompt = fetch("/apply-template", params)["prompt"]
    tokens = fetch("/tokenize", dict(content=prompt, parse_special=True, add_special=True))[
        "tokens"
    ]
    if not isinstance(tokens, list) or not tokens:
        raise Invalid("local_token_count")
    return len(tokens)


def request(params: Data) -> tuple[Data, Data]:
    result = fetch("/v1/chat/completions", params)
    usage = result.get("usage") or {}
    if result.get("model") != MODEL:
        raise Invalid("local_model_mismatch")
    usage["response_model"] = MODEL
    choices = result.get("choices", [])
    if len(choices) != 1 or choices[0].get("finish_reason") == "length":
        return {}, usage
    msg = choices[0]["message"]
    if "tools" not in params:
        return dict(raw=msg.get("content")), usage
    tools = msg.get("tool_calls") or []
    if len(tools) != 1:
        return {}, usage
    fn = tools[0]["function"]
    body = dict(raw=fn["arguments"])
    if fn["name"] != "reply_to_customer":
        body["name"] = fn["name"]
    return body, usage
