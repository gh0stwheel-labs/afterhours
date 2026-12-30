"""Four local generations on two public examples. No database or external API."""

import argparse
import hashlib
import http.client
import json
import os
import re
import secrets
import subprocess
import time
from pathlib import Path

from afterhours.agent import confirm, event, initial
from afterhours.contracts import CARDS, ROOT, corpus
from afterhours.fixture import HELPFUL
from afterhours.provider import Live, decode

MODEL = "qwen3-4b-2507"
WEIGHTS = "4bbe1f2f8ebe69fad3be8e15d69f220b06448a9dd26f82d7d81cce88ebfc39fd"


def request_for(text, lessons):
    client = Live(
        dict(
            api_style="chat",
            models={"support": MODEL},
            OUTPUT_TOKENS=640,
            params={"temperature": 0, "seed": 42},
        )
    )
    state = initial("smoke", "baseline")
    state["step"] = 1
    event(state, "customer", text=text)
    params = client.params(
        "support",
        dict(
            events=state["events"],
            knowledge=CARDS,
            lessons=lessons,
            confirmed_facts=state["facts"],
            procedure=state["procedure"],
            environment=state["environment"],
        ),
    )
    # This llama.cpp build rejects response_format alongside tools.
    schema = params.pop("response_format")["json_schema"]["schema"]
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
    params["tool_choice"] = "required"
    params["messages"][0]["content"] += (
        "\nChoose exactly one function. For a reply or clarification, call reply_to_customer. Keep facts absent unless the customer explicitly stated them. Keep all answers concise."
        '\nThe empty update is {"purpose":null,"items":null,"channel":null,"source_event_ids":[],"requested":null}. Start from this object. Write only explicitly confirmed changes. A question is not a transaction request. Ask for missing context before giving channel instructions.'
    )
    if not re.search(r"\d", text):
        for tool in params["tools"]:
            tool["function"]["parameters"]["$defs"]["Evidence"]["properties"]["items"] = {
                "type": "null"
            }
    return params, state


def fetch(port, token, payload=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=90 if payload else 2)
    try:
        conn.request(
            "POST" if payload else "GET",
            "/v1/chat/completions" if payload else "/health",
            body=json.dumps(payload, ensure_ascii=False).encode() if payload else None,
            headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
        )
        response = conn.getresponse()
        if response.status != 200:
            raise OSError(f"local HTTP {response.status}")
        return json.loads(response.read())
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", type=Path, required=True)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--port", type=int, default=18437)
    args = parser.parse_args()
    with args.weights.open("rb") as fh:
        if hashlib.file_digest(fh, "sha256").hexdigest() != WEIGHTS:
            parser.error("Expected Qwen3-4B-Instruct-2507 UD-Q4_K_XL. Check the file digest.")
    token = secrets.token_urlsafe(32)
    out = ROOT / "reports"
    out.mkdir(exist_ok=True)
    rows = []
    report = out / f"qwen-pair-{time.time_ns()}.json"
    print(report, flush=True)
    with report.with_suffix(".log").open("w") as log:
        server = subprocess.Popen(
            [
                args.server.resolve(),
                "-m",
                args.weights.resolve(),
                "--offline",
                "--no-ui",
                "--host",
                "127.0.0.1",
                "--port",
                str(args.port),
                "--alias",
                MODEL,
                "--ctx-size",
                "32768",
                "--parallel",
                "1",
                "--jinja",
            ],
            env=dict(HOME=os.environ["HOME"], PATH="/usr/bin:/bin", LLAMA_API_KEY=token),
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            for _ in range(150):
                if server.poll() is not None:
                    raise SystemExit("Local model failed to start. Check the log.")
                try:
                    if fetch(args.port, token).get("status") == "ok":
                        break
                except OSError:
                    pass
                time.sleep(0.4)
            else:
                raise SystemExit("Model startup timed out")
            for name, msg, order in (
                ("ambiguous", corpus()[0].opening_message, ("base", "lesson")),
                ("known", "Покупаю квартиру. Как внести депозит за бронь?", ("lesson", "base")),
            ):
                for arm in order:
                    lessons = [] if arm == "base" else [HELPFUL.render()]
                    params, state = request_for(msg, lessons)
                    row = dict(case=name, arm=arm, message=msg, lessons=lessons)
                    rows.append(row)
                    start = time.perf_counter_ns()
                    try:
                        result = fetch(args.port, token, params)
                        row.update(
                            usage=result["usage"], message_out=result["choices"][0]["message"]
                        )
                        (tool,) = row["message_out"]["tool_calls"]
                        fn = tool["function"]
                        body = {"raw": fn["arguments"]}
                        if fn["name"] != "reply_to_customer":
                            body["name"] = fn["name"]
                        answer = decode("support", body)
                        confirm(state, answer.facts)
                        row.update(valid_structure=True, output=answer.data())
                        print(name, arm, answer.data().get("text", fn["name"]), flush=True)
                    except Exception as exc:
                        row.update(error=str(exc)[:350])
                        print(name, arm, "invalid", flush=True)
                    finally:
                        row["elapsed_ns"] = time.perf_counter_ns() - start
                        report.write_text(
                            json.dumps(
                                dict(
                                    weights_sha256=WEIGHTS,
                                    seed=42,
                                    temperature=0,
                                    observations=rows,
                                ),
                                ensure_ascii=False,
                                indent=2,
                            )
                        )
        finally:
            if server.poll() is None:
                server.terminate()
            server.wait(timeout=15)
    if any("error" in row for row in rows):
        raise SystemExit("Invalid observations. Inspect the saved report.")


if __name__ == "__main__":
    main()
