"""Launch one isolated local Qwen server and export a blinded pilot."""

import argparse
import asyncio
import hashlib
import http.client
import os
import secrets
import shlex
import socket
import subprocess
import time
from pathlib import Path

from afterhours import qwen
from afterhours.blind_pilot import generate, import_verdicts


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("generate", "import"))
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    if args.command == "import":
        import_verdicts(args.folder)
        return
    for line in Path(".env").read_text().splitlines():
        key, sep, value = line.partition("=")
        if sep and key and not key.startswith("#"):
            parts = shlex.split(value)
            os.environ.setdefault(key, parts[0] if parts else "")
    binary = Path(os.environ["QWEN_SERVER"]).expanduser().resolve()
    weights = Path(os.environ["QWEN_WEIGHTS"]).expanduser().resolve()
    with weights.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != qwen.WEIGHTS:
            raise RuntimeError("weight digest mismatch")
    os.environ["AFTERHOURS_HYBRID"] = "1"
    os.environ["QWEN_SESSION"] = secrets.token_urlsafe(32)
    # The transport is restricted to this local server; no cloud client is called.
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    original = http.client.HTTPConnection

    def local_connection(host, *a, **kw):
        if host != "host.docker.internal":
            raise RuntimeError("unexpected host")
        return original("127.0.0.1", port, **kw)

    qwen.http.client.HTTPConnection = local_connection
    args.folder.parent.mkdir(parents=True, exist_ok=True)
    log = args.folder.parent / (args.folder.name + "-server.log")
    with log.open("x") as out:
        server = subprocess.Popen(
            [
                str(binary),
                "-m",
                str(weights),
                "--offline",
                "--no-ui",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--alias",
                qwen.MODEL,
                "--ctx-size",
                "32768",
                "--parallel",
                "1",
                "--jinja",
            ],
            env=dict(
                HOME=os.environ["HOME"],
                PATH="/usr/bin:/bin",
                LLAMA_API_KEY=os.environ["QWEN_SESSION"],
            ),
            stdout=out,
            stderr=subprocess.STDOUT,
        )
        try:
            for _ in range(150):
                if server.poll() is not None:
                    raise RuntimeError("server failed; see server log")
                try:
                    conn = original("127.0.0.1", port, timeout=2)
                    conn.request(
                        "GET",
                        "/health",
                        headers={"Authorization": "Bearer " + os.environ["QWEN_SESSION"]},
                    )
                    status = conn.getresponse().status
                    conn.close()
                    if status == 200:
                        break
                except OSError:
                    pass
                time.sleep(0.4)
            else:
                raise RuntimeError("server startup timeout")
            asyncio.run(generate(args.folder))
        finally:
            if server.poll() is None:
                server.terminate()
            server.wait(timeout=15)


if __name__ == "__main__":
    main()
