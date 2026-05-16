#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path


def key(host: str) -> str:
    if "LITELLM_MASTER_KEY" in __import__("os").environ:
        return __import__("os").environ["LITELLM_MASTER_KEY"]
    path = Path.home() / ".config/opencode/opencode.jsonc"
    if path.exists():
        text = path.read_text()
        marker = '"apiKey": "'
        idx = text.find(marker)
        if idx != -1:
            rest = text[idx + len(marker) :]
            return rest.split('"', 1)[0]
    cmd = [
        "ssh",
        "-o",
        "ConnectTimeout=5",
        host,
        "python3 - <<'PY'\nfrom pathlib import Path\ntext = Path('/Users/radbot/Services/litellm/runtime/.env').read_text()\nfor line in text.splitlines():\n    if line.startswith('LITELLM_MASTER_KEY=') or line.startswith('MASTER_KEY='):\n        print(line.split('=',1)[1])\n        break\nPY",
    ]
    return subprocess.check_output(cmd, text=True).strip()


def call(base: str, host: str, path: str, method: str = "GET", body: dict | None = None) -> str:
    req = urllib.request.Request(f"{base.rstrip('/')}{path}", method=method)
    req.add_header("Authorization", f"Bearer {key(host)}")
    if body is not None:
        payload = json.dumps(body).encode("utf-8")
        req.add_header("Content-Type", "application/json")
        req.data = payload
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.read().decode("utf-8", "replace")


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument(
        "cmd", choices=["models", "model-info", "health", "delete-model", "get-fallback", "set-context-fallback"]
    )
    p.add_argument("--base", default="http://macmini.lan:4000")
    p.add_argument("--host", default="macmini.lan")
    p.add_argument("--id")
    p.add_argument("--model")
    p.add_argument("--fallback-model")
    args = p.parse_args()

    if args.cmd == "models":
        print(call(args.base, args.host, "/v1/models"))
        return 0
    if args.cmd == "model-info":
        print(call(args.base, args.host, "/model/info"))
        return 0
    if args.cmd == "health":
        print(call(args.base, args.host, "/health"))
        return 0
    if args.cmd == "delete-model":
        if not args.id:
            print("--id required", file=sys.stderr)
            return 2
        print(call(args.base, args.host, "/model/delete", method="POST", body={"id": args.id}))
        return 0
    if args.cmd == "get-fallback":
        if not args.model:
            print("--model required", file=sys.stderr)
            return 2
        print(call(args.base, args.host, f"/fallback/{args.model}?fallback_type=context_window"))
        return 0
    if args.cmd == "set-context-fallback":
        if not args.model or not args.fallback_model:
            print("--model and --fallback-model required", file=sys.stderr)
            return 2
        print(
            call(
                args.base,
                args.host,
                "/fallback",
                method="POST",
                body={
                    "model": args.model,
                    "fallback_models": [args.fallback_model],
                    "fallback_type": "context_window",
                },
            )
        )
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
