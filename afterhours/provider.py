"""A single metered boundary for every role, including retries and smoke probes."""

from __future__ import annotations

import asyncio
import json
import os
import time
from decimal import Decimal
from functools import cache
from typing import Protocol
from urllib.parse import urlsplit

import tiktoken
from openai import APIError, AsyncOpenAI, pydantic_function_tool
from psycopg.types.json import Jsonb
from pydantic import ValidationError, create_model

from . import qwen
from .contracts import (
    PROMPTS,
    TOOLS,
    Analysis,
    Call,
    Contract,
    Data,
    Disclosure,
    Evidence,
    Exhausted,
    Invalid,
    Judgments,
    Proposal,
    Reply,
    Role,
    Transient,
    digest,
    uid,
)
from .db import DB
from .improver import SelfEdit, system_prompt
from .privacy import clean, owner

OUTPUTS: dict[Role, type[Contract]] = {
    "support": Reply,
    "simulator": Disclosure,
    "analyze": Analysis,
    "reflect": Proposal,
    "judge": Judgments,
}
FUNCTIONS = [
    pydantic_function_tool(
        create_model(name, __base__=Contract, arguments=(schema, ...), facts=(Evidence, ...)),
        name=name,
    )
    for name, schema in TOOLS.items()
]
ROLES: tuple[Role, ...] = ("support", "simulator", "analyze", "reflect", "judge")


def positive(name: str) -> int:
    val = int(os.getenv(name) or "0")
    if val <= 0:
        raise Invalid("missing_limit_" + name)
    return val


def authorized(identity: str, chat: bool) -> bool:
    if os.getenv("LIVE_CHAT" if chat else "LIVE_DREAM") != "1":
        return False
    if identity == "cli":
        return os.getenv("LIVE_CLI") == "1"
    return any(
        owner(int(x)) == identity
        for x in os.getenv("TELEGRAM_ALLOWLIST", "").split(",")
        if x.strip().isdigit()
    )


def round_access(identity: str, cfg: Data, chat: bool = False) -> bool:
    if cfg.get("offline_rsi"):
        return bool(
            not chat
            and identity == cfg.get("local_owner")
            and cfg.get("hybrid")
            and os.getenv("OFFLINE_RSI") == "1"
            and os.getenv("QWEN_SESSION")
            and not any(
                os.getenv(k) for k in ("OPENAI_API_KEY", "JUDGE_API_KEY", "LANGFUSE_SECRET_KEY")
            )
        )
    return authorized(identity, chat)


def profile(live: bool, require_key: bool = True) -> Data:
    cfg: Data = {
        "calls": positive("CYCLE_CALLS") if os.getenv("CYCLE_CALLS") else 300,
        "seconds": positive("CYCLE_SECONDS") if os.getenv("CYCLE_SECONDS") else 900,
        "dream_concurrency": positive("DREAM_CONCURRENCY") if os.getenv("DREAM_CONCURRENCY") else 1,
        "live": live,
        "models": {r: "fixture-" + r for r in ROLES},
        "self_judge": False,
    }
    if not live:
        return cfg
    models = {
        "support": os.getenv("SUPPORT_MODEL"),
        "simulator": os.getenv("SIMULATOR_MODEL") or os.getenv("SUPPORT_MODEL"),
        "judge": os.getenv("JUDGE_MODEL"),
        "analyze": os.getenv("JUDGE_MODEL"),
        "reflect": os.getenv("REFLECTOR_MODEL") or os.getenv("SUPPORT_MODEL"),
    }
    base = os.getenv("OPENAI_BASE_URL", "")
    judge = os.getenv("JUDGE_BASE_URL") or base
    hybrid = os.getenv("AFTERHOURS_HYBRID") == "1"
    if hybrid:
        local_model = os.environ.get("QWEN_MODEL", qwen.MODEL)
        if (
            local_model != qwen.MODEL
            or judge != base
            or base != "https://api.openai.com/v1"
            or os.getenv("API_STYLE") != "responses"
            or models["judge"] == local_model
        ):
            raise Invalid("invalid_hybrid_profile")
        for role in ROLES:
            if role != "judge":
                models[role] = local_model
        cfg.update(
            hybrid=True,
            weights=qwen.WEIGHTS,
            local_build=os.getenv("QWEN_BUILD", "unknown"),
            local_seed=int(os.getenv("QWEN_SEED", "42")),
        )
    if os.getenv("OFFLINE_RSI") == "1":
        cfg["offline_rsi"] = True
        cfg["local_owner"] = "cli-rsi-" + os.environ.get("RSI_STUDY", "default")
        if not round_access(cfg["local_owner"], cfg) or models["judge"] != "gpt-6.1-terra":
            raise Invalid("invalid_offline_profile")
        require_key = False
    if (
        not all(models.values())
        or require_key
        and (not os.getenv("OPENAI_API_KEY") or (judge != base and not os.getenv("JUDGE_API_KEY")))
    ):
        raise Invalid("missing_live_credentials")
    for url in (base, judge):
        parsed = urlsplit(url)
        if (
            not parsed.hostname
            or parsed.username
            or parsed.query
            or (
                parsed.scheme != "https"
                and not (parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1"})
            )
        ):
            raise Invalid("invalid_endpoint")
    prices = json.loads(os.getenv("MODEL_PRICES") or "{}", parse_float=str)
    if hybrid:
        prices[qwen.MODEL] = dict(input="0", output="0", cached="0")
    for m in models.values():
        for field in [
            "input",
            "output",
            *(field for field in ("cached", "write") if field in prices.get(m, {})),
        ]:
            p = Decimal(str(prices.get(m, {}).get(field, "-1")))
            if not p.is_finite() or p < 0:
                raise Invalid("missing_price")
    cfg.update(
        models=models,
        prices=prices,
        endpoints=[digest(base), digest(judge)],
        self_judge=models["judge"] in [models["support"], models["reflect"]],
        cost_source=os.getenv("COST_SOURCE", "tariff"),
        params={},
        api_style=os.getenv("API_STYLE", "responses"),
        margin=int(os.getenv("INPUT_MARGIN_PERCENT", "10")),
        concurrency=int(os.getenv("LLM_CONCURRENCY", "4")),
    )
    if cfg["api_style"] not in {"responses", "chat"} or cfg["margin"] < 0 or cfg["concurrency"] < 1:
        raise Invalid("invalid_api_profile")
    for name in ("CONTEXT_TOKENS", "OUTPUT_TOKENS", "CHAT_TOKENS", "CYCLE_TOKENS"):
        cfg[name] = positive(name)
    if hybrid:
        if cfg["cost_source"] != "tariff" or cfg["CONTEXT_TOKENS"] > 32768:
            raise Invalid("invalid_hybrid_limits")
        cfg["local_output"] = min(positive("QWEN_OUTPUT_TOKENS"), cfg["OUTPUT_TOKENS"])
    for name in ("CHAT_USD", "CYCLE_USD", "DAILY_USD"):
        value = Decimal(os.getenv(name) or "0")
        if not value.is_finite() or value <= 0:
            raise Invalid("missing_limit_" + name)
        cfg[name] = str(value)
    if cfg["cost_source"] not in ("provider", "tariff"):
        raise Invalid("unknown_cost_source")
    if os.getenv("MODEL_SEED"):
        if cfg["api_style"] == "responses":
            raise Invalid("responses_seed_unsupported")
        cfg["params"]["seed"] = int(os.environ["MODEL_SEED"])
    if os.getenv("MODEL_TEMPERATURE"):
        cfg["params"]["temperature"] = float(os.environ["MODEL_TEMPERATURE"])
    return cfg


class Provider(Protocol):
    async def request(self, role: Role, payload: Data) -> tuple[Data, Data]: ...


@cache
def encoding() -> tiktoken.Encoding:
    return tiktoken.get_encoding("o200k_base")


def estimate_tokens(obj: object) -> int:
    return len(
        encoding().encode_ordinary(json.dumps(obj, ensure_ascii=False, separators=(",", ":")))
    )


class Live:
    def __init__(self, cfg: Data):
        self.cfg = cfg
        self.review_lock = asyncio.Lock()
        self.local_slot = asyncio.Lock()

    def client(self, role: Role) -> AsyncOpenAI:
        if self.cfg.get("offline_rsi"):
            raise Invalid("offline_only")
        if self.local(role):
            raise Invalid("cloud_fallback_forbidden")
        judge = role in {"judge", "analyze"}
        url = (os.getenv("JUDGE_BASE_URL") if judge else None) or os.environ["OPENAI_BASE_URL"]
        key = (os.getenv("JUDGE_API_KEY") if judge else None) or os.environ["OPENAI_API_KEY"]
        return AsyncOpenAI(base_url=url, api_key=key, max_retries=0, timeout=45)

    def local(self, role: Role) -> bool:
        return bool(self.cfg.get("hybrid") and role != "judge")

    async def availability(self) -> list[str]:
        checked: set[tuple[str, str]] = set()
        if self.cfg.get("hybrid"):
            await asyncio.to_thread(qwen.available)
            checked.add(("local", qwen.MODEL))
        for role in ROLES:
            if self.local(role):
                continue
            model = self.cfg["models"][role]
            identity = (self.cfg["endpoints"][int(role in ("judge", "analyze"))], model)
            if identity in checked:
                continue
            try:
                async with self.client(role) as client:
                    found = await client.models.retrieve(model)
                    if found.id != model:
                        raise Invalid("model_identity_mismatch_" + model)
            except APIError as exc:
                raise Invalid(f"model_lookup_{type(exc).__name__}_{model}") from None
            checked.add(identity)
        return sorted({x[1] for x in checked})

    def params(self, role: Role, payload: Data) -> Data:
        target_self = role == "reflect" and payload.get("target") == "self"
        schema = pydantic_function_tool(SelfEdit if target_self else OUTPUTS[role])["function"][
            "parameters"
        ]
        instruction = system_prompt(role, payload, PROMPTS[role])
        if not self.local(role) and self.cfg["api_style"] == "responses":
            request: Data = dict(
                model=self.cfg["models"][role],
                instructions=instruction,
                input=json.dumps(payload, ensure_ascii=False),
                truncation="disabled",
                text={
                    "format": {
                        "type": "json_schema",
                        "name": role,
                        "strict": True,
                        "schema": schema,
                    }
                },
            )
            if role == "support":
                request.update(
                    tools=[{"type": "function", **f["function"]} for f in FUNCTIONS],
                    parallel_tool_calls=False,
                )
                if payload.get("probe"):
                    request["tool_choice"] = {"type": "function", "name": "get_payment_options"}
            return strict_schema(request)
        params: Data = dict(
            model=self.cfg["models"][role],
            messages=[
                {"role": "system", "content": instruction},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {"name": role, "strict": True, "schema": schema},
            },
            max_completion_tokens=self.cfg["OUTPUT_TOKENS"],
            **self.cfg["params"],
        )
        if role == "support":
            params.update(tools=FUNCTIONS, parallel_tool_calls=False)
            if payload.get("probe"):
                params["tool_choice"] = {
                    "type": "function",
                    "function": {"name": "get_payment_options"},
                }
        params = strict_schema(params)
        if self.local(role):
            params.update(
                max_completion_tokens=self.cfg["local_output"],
                temperature=0,
                seed=self.cfg["local_seed"],
            )
            return qwen.adapt(params, role, payload)
        return params

    async def inputs(self, role: Role, payload: Data) -> int:
        params = self.params(role, payload)
        if self.local(role):
            return await asyncio.to_thread(qwen.inputs, params)
        if self.cfg["api_style"] == "responses":
            async with self.client(role) as client:
                count = await client.responses.input_tokens.count(**params)
                if not isinstance(count.input_tokens, int) or count.input_tokens <= 0:
                    raise Invalid("invalid_token_count")
                return count.input_tokens
        return await asyncio.to_thread(estimate_tokens, params)

    async def request(self, role: Role, payload: Data) -> tuple[Data, Data]:
        params = self.params(role, payload)
        if self.local(role):
            # llama.cpp runs one slot. A queued call must not spend its socket
            # timeout waiting for the preceding generation to leave that slot.
            async with self.local_slot:
                return await asyncio.to_thread(qwen.request, params)
        async with self.client(role) as client:
            if self.cfg["api_style"] == "responses":
                response = await client.responses.create(
                    **params,
                    **self.cfg["params"],
                    max_output_tokens=self.cfg["OUTPUT_TOKENS"],
                    service_tier="default",
                    store=False,
                    prompt_cache_options={"mode": "explicit", "ttl": "30m"},
                )
                if not response.usage:
                    raise Invalid("missing_usage")
                u = response.usage
                usage: Data = dict(
                    response_model=response.model,
                    prompt_tokens=u.input_tokens,
                    completion_tokens=u.output_tokens,
                    total_tokens=u.total_tokens,
                    prompt_tokens_details=u.input_tokens_details.model_dump()
                    if u.input_tokens_details
                    else {},
                    reasoning_tokens=u.output_tokens_details.reasoning_tokens
                    if u.output_tokens_details
                    else None,
                )
                if response.status != "completed":
                    return {}, usage
                tools = [x for x in response.output if x.type == "function_call"]
                if len(tools) == 1:
                    return {"name": tools[0].name, "raw": tools[0].arguments}, usage
                return ({} if tools else {"raw": response.output_text}), usage
            result = await client.chat.completions.create(**params)
        if not result.usage:
            raise Invalid("missing_usage")
        usage = result.usage.model_dump()
        usage["response_model"] = result.model
        usage["fingerprint"] = result.system_fingerprint
        if not result.choices:
            return {}, usage
        msg = result.choices[0].message
        if msg.tool_calls:
            if len(msg.tool_calls) != 1 or msg.tool_calls[0].type != "function":
                return {}, usage
            tool = msg.tool_calls[0].function
            return {"name": tool.name, "raw": tool.arguments}, usage
        return {"raw": msg.content}, usage


def strict_schema(params: Data) -> Data:
    # Strip JSON Schema defaults on a copy, leaving every field explicitly required.
    def omit_defaults(value: Data) -> Data:
        value.pop("default", None)
        return value

    return dict(json.loads(json.dumps(params), object_hook=omit_defaults))


def price(
    cfg: Data, model: str, inputs: int, outputs: int, cache: int = 0, writes: int = 0
) -> Decimal:
    rates = cfg["prices"][model]
    if cache and "cached" not in rates:
        raise Invalid("missing_cache_rate")
    if writes and "write" not in rates:
        raise Invalid("missing_write_rate")
    return (
        (inputs - cache - writes) * Decimal(str(rates["input"]))
        + outputs * Decimal(str(rates["output"]))
        + cache * Decimal(str(rates.get("cached", 0)))
        + writes * Decimal(str(rates.get("write", 0)))
    ) / 1_000_000


def decode(role: Role, body: Data, *, target_self: bool = False) -> Contract:
    if "raw" in body:
        raw = json.loads(body["raw"] or "{}")
        if not isinstance(raw, dict):
            raise ValueError("wrong_response")
        if "name" in body:
            if role != "support" or body["name"] not in TOOLS:
                raise Invalid("forbidden_tool")
            raw["name"] = body["name"]
        body = raw
    schema = Call if role == "support" and "name" in body else OUTPUTS[role]
    if role == "reflect" and target_self:
        schema = SelfEdit
    result = schema.model_validate(body)
    if isinstance(result, Reply):
        try:
            result.text = clean(result.text)
        except Invalid:
            raise ValueError("unsafe_output") from None
    if isinstance(result, Analysis):
        for failure in result.failures:
            failure.hypothesis = clean(failure.hypothesis)
            failure.expected_behavior = clean(failure.expected_behavior)
    if isinstance(result, (Proposal, SelfEdit)):
        for key in ("rationale", "expected_effect", "counterexample"):
            val = getattr(result, key).strip()
            setattr(result, key, val)
            if val and clean(val) != val:
                raise Invalid("private_proposal")
    return result


class Meter:
    def __init__(
        self, db: DB, provider: Provider, cfg: Data, run: str, sid: str, chat: bool = False
    ):
        self.db, self.provider, self.cfg, self.run, self.sid, self.chat = (
            db,
            provider,
            cfg,
            run,
            sid,
            chat,
        )
        self.trace: str | None = None
        self.thread: str | None = None
        self.steps = 0

    async def reserve(self, role: Role, input_size: int) -> str:
        cfg = self.cfg
        live = cfg["live"]
        model = cfg["models"][role]
        inputs = (input_size * (100 + cfg["margin"]) + 99) // 100 if live else 0
        output = (
            cfg["local_output"]
            if cfg.get("hybrid") and role != "judge"
            else cfg.get("OUTPUT_TOKENS", 0)
        )
        tokens = inputs + output if live else 0
        if live and tokens > cfg["CONTEXT_TOKENS"]:
            raise Exhausted("context_limit")
        annotation = cfg.get("offline_rsi") and role == "judge"
        if annotation:
            tokens = 0  # External reviews count as calls. Codex token usage is unavailable.
        usd = price(cfg, model, inputs, output) if live and not annotation else Decimal(0)
        if live and not annotation and "write" in cfg["prices"][model]:
            usd = max(usd, price(cfg, model, inputs, cfg["OUTPUT_TOKENS"], writes=inputs))
        run_kind = "CHAT" if self.chat else "CYCLE"
        async with self.db.conn.transaction():
            await self.db.execute("SELECT pg_advisory_xact_lock(802407)")
            scope = await self.db.one(
                "SELECT owner,mode FROM scopes WHERE id=%s AND NOT closed AND expires>now() FOR SHARE",
                self.sid,
            )
            if not scope or live != (scope["mode"] == "live"):
                raise Invalid("inactive_scope")
            if live and not round_access(scope["owner"], cfg, self.chat):
                raise Invalid("paid_disabled")
            if not self.chat and not await self.db.one(
                """SELECT id FROM experiments WHERE id=%s AND scope=%s
                AND decision IS NULL AND coalesce(started,created) + %s*interval '1 second'>clock_timestamp()""",
                self.run,
                self.sid,
                cfg["seconds"],
            ):
                raise Exhausted("expired_or_cancelled")
            used = await self.db.one(
                "SELECT count(*) n,coalesce(sum(tokens),0) tokens,coalesce(sum(usd),0) usd FROM calls WHERE run=%s",
                self.run,
            )
            if used["n"] >= cfg["calls"]:
                raise Exhausted("call_limit")
            if live:
                daily = await self.db.one("""SELECT coalesce(sum(usd),0) usd FROM calls WHERE live AND
                    created>=date_trunc('day',now(),'UTC')""")
                if (
                    used["tokens"] + tokens > cfg[run_kind + "_TOKENS"]
                    or used["usd"] + usd > Decimal(cfg[run_kind + "_USD"])
                    or daily["usd"] + usd > Decimal(cfg["DAILY_USD"])
                ):
                    raise Exhausted("budget_limit")
            cid = uid()
            await self.db.execute(
                """INSERT INTO calls(id,run,trace,role,model,live,tokens,usd,reserved_tokens,reserved_usd,session_id)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                cid,
                self.run,
                self.trace,
                role,
                model,
                live,
                tokens,
                usd,
                tokens,
                usd,
                self.thread,
            )
            return cid

    async def ask(self, role: Role, payload: Data) -> Contract:
        for attempt in range(2):
            if role == "support":
                if self.steps >= 4:
                    raise Invalid("turn_limit")
                self.steps += 1
            try:
                if self.cfg["live"]:
                    scope = await self.db.one(
                        "SELECT owner FROM scopes WHERE id=%s AND NOT closed AND expires>now()",
                        self.sid,
                    )
                    if (
                        not scope
                        or not round_access(scope["owner"], self.cfg, self.chat)
                        or not isinstance(self.provider, Live)
                    ):
                        raise Invalid("paid_disabled")
                    async with self.db.slot("llm", self.cfg["concurrency"]) as acquired:
                        if not acquired:
                            raise Transient("concurrency_limit")
                        size = await self.provider.inputs(role, payload)
                        cid = await self.reserve(role, size)
                        start = time.monotonic_ns()
                        body, usage = await self.provider.request(role, payload)
                else:
                    cid = await self.reserve(role, 0)
                    start = time.monotonic_ns()
                    body, usage = await self.provider.request(role, payload)
            except (APIError, TimeoutError, OSError) as exc:
                status = getattr(exc, "status_code", None)
                rejected = isinstance(status, int) and status < 500 and status not in (408, 429)
                raise (Invalid if rejected else Transient)(type(exc).__name__) from None
            elapsed = time.monotonic_ns() - start
            tokens, cost = 0, Decimal(0)
            if self.cfg["live"]:
                try:
                    inp, out = usage["prompt_tokens"], usage["completion_tokens"]
                    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0) or 0
                    written = (usage.get("prompt_tokens_details") or {}).get(
                        "cache_write_tokens", 0
                    ) or 0
                    if (
                        not 0 <= cached <= cached + written <= inp
                        or inp + out > self.cfg["CONTEXT_TOKENS"]
                        or not 0
                        <= out
                        <= (
                            self.cfg["local_output"]
                            if self.cfg.get("hybrid") and role != "judge"
                            else self.cfg["OUTPUT_TOKENS"]
                        )
                        or inp + out != usage["total_tokens"]
                    ):
                        raise Invalid("usage_contract")
                    tokens = inp + out
                    cost = (
                        Decimal(str(usage["cost"]))
                        if self.cfg["cost_source"] == "provider"
                        else price(self.cfg, self.cfg["models"][role], inp, out, cached, written)
                    )
                    if not cost.is_finite() or cost < 0:
                        raise Invalid("invalid_cost")
                except (KeyError, TypeError, ValueError, ArithmeticError):
                    raise Invalid("missing_usage") from None
            usage = {
                k: v
                for k, v in usage.items()
                if k
                in {
                    "prompt_tokens",
                    "completion_tokens",
                    "total_tokens",
                    "response_model",
                    "fingerprint",
                    "prompt_tokens_details",
                    "reasoning_tokens",
                }
            }
            row = await self.db.one(
                """UPDATE calls SET measured=true,tokens=%s,usd=%s,usage=%s,elapsed_ns=%s
                WHERE id=%s RETURNING reserved_usd,reserved_tokens""",
                tokens,
                cost,
                Jsonb(usage),
                elapsed,
                cid,
            )
            if row["reserved_usd"] < cost or row["reserved_tokens"] < tokens:
                raise Invalid("price_contract")
            if self.cfg["live"]:
                await asyncio.to_thread(
                    telemetry,
                    self.trace or self.run,
                    self.thread or self.run,
                    "model",
                    {
                        "role": role,
                        "model": self.cfg["models"][role],
                        "input": inp,
                        "output": out,
                        "usd": str(cost),
                        "experiment": None if self.chat else self.run,
                        "research_stage": getattr(self, "stage", None),
                        "elapsed_ns": elapsed,
                    },
                )
            try:
                return decode(role, body, target_self=payload.get("target") == "self")
            except (ValidationError, ValueError, TypeError):
                if attempt:
                    raise Invalid("invalid_schema") from None
        raise Invalid("invalid_schema")


def telemetry(trace: str, session: str, kind: str, fields: Data) -> None:
    if not all(os.getenv("LANGFUSE_" + key) for key in ("BASE_URL", "SECRET_KEY", "PUBLIC_KEY")):
        return
    try:
        from langfuse import get_client, propagate_attributes

        client = get_client()
        with client.start_as_current_observation(
            name=kind, trace_context={"trace_id": trace}, metadata=fields
        ):
            with propagate_attributes(session_id=session):
                if kind == "model":
                    with client.start_as_current_observation(
                        name=fields["role"],
                        as_type="generation",
                        model=fields["model"],
                        usage_details={"input": fields["input"], "output": fields["output"]},
                        cost_details={"total": float(fields["usd"])},
                    ):
                        pass
                if kind == "turn":
                    for name in fields["tools"]:
                        with client.start_as_current_observation(name=name, as_type="tool"):
                            pass
                if kind == "decision":
                    client.create_score(
                        trace_id=trace,
                        name="gate",
                        value=fields["decision"],
                        data_type="CATEGORICAL",
                    )
        if kind == "decision":
            client.flush()
    except Exception:
        return
