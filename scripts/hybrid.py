"""Run Qwen on macOS and use the normal metered CLI inside Docker Desktop."""

import argparse
import hashlib
import http.client
import os
import secrets
import subprocess
import time
from pathlib import Path

from afterhours.qwen import WEIGHTS

COMMANDS = {
    "review": [],
    "budget": ["meta-budget", "--rounds", "1"],
    "models": ["models"],
    "local": ["local-check"],
    "rehearse": ["test"],
    "preflight": ["preflight", "--meta"],
    "pilot": ["pilot"],
    "round": ["meta-run", "--mode", "live"],
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=COMMANDS)
    parser.add_argument("--paid", action="store_true")
    args = parser.parse_args()
    paid = args.command in ("preflight", "pilot", "round")
    if paid != args.paid:
        parser.error("Use --paid only for one preflight, pilot or round")
    Path("reports").mkdir(exist_ok=True)
    paths = {}
    for line in Path(".env").read_text().splitlines():
        k, _, v = line.partition("=")
        if k in ("QWEN_SERVER", "QWEN_WEIGHTS"):
            paths[k] = Path(v.strip().strip("\"'")).expanduser().resolve()
    binary = paths["QWEN_SERVER"]
    weights = paths["QWEN_WEIGHTS"]
    with weights.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != WEIGHTS:
            parser.error("unexpected Qwen weight digest")
    with binary.open("rb") as f:
        build = hashlib.file_digest(f, "sha256").hexdigest()
    token = secrets.token_urlsafe(32)
    command = [
        "docker",
        "compose",
        "run",
        "--rm",
        "-e",
        "AFTERHOURS_HYBRID=1",
        "-e",
        "QWEN_SESSION",
        "-e",
        "QWEN_BUILD",
        "-e",
        f"LIVE_CLI={int(paid)}",
        "-e",
        f"LIVE_DREAM={int(paid)}",
        "-e",
        "LIVE_CHAT=0",
    ]
    if args.command == "rehearse":
        command += [
            "-e",
            "AFTERHOURS_HYBRID=0",
            "-e",
            "PYTEST_ADDOPTS=tests/test_hybrid.py -s --tb=short",
        ]
    if args.command in ("local", "budget", "rehearse", "review"):
        for k in ("OPENAI_API_KEY", "JUDGE_API_KEY", "LANGFUSE_SECRET_KEY"):
            command.extend(["-e", k + "="])
    if args.command == "review":
        command += [
            "-e",
            "OFFLINE_RSI=1",
            "-e",
            "RSI_STUDY",
            "--entrypoint",
            "python",
            "app",
            "-m",
            "afterhours.review",
        ]
    else:
        command += ["app", *COMMANDS[args.command]]

    def run():
        return subprocess.run(
            command, env=dict(os.environ, QWEN_SESSION=token, QWEN_BUILD=build)
        ).returncode

    if args.command == "budget":
        raise SystemExit(run())
    with open("reports/hybrid-server.log", "w") as log:
        server = subprocess.Popen(
            [
                binary,
                "-m",
                weights,
                "--offline",
                "--no-ui",
                "--host",
                "127.0.0.1",
                "--port",
                "18437",
                "--alias",
                "qwen3-4b-2507",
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
                    raise SystemExit("Qwen failed. See reports/hybrid-server.log")
                conn = http.client.HTTPConnection("127.0.0.1", 18437, timeout=2)
                try:
                    conn.request("GET", "/health", headers={"Authorization": "Bearer " + token})
                    if conn.getresponse().status == 200:
                        break
                except OSError:
                    pass
                finally:
                    conn.close()
                time.sleep(0.4)
            else:
                raise SystemExit("Qwen startup timeout")
            raise SystemExit(run())
        finally:
            if server.poll() is None:
                server.terminate()
            server.wait(timeout=15)


if __name__ == "__main__":
    main()
