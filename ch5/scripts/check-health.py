#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request


def sh(cmd: list[str]) -> str:
    return subprocess.check_output(cmd, text=True).strip()


def master_key(host: str) -> str:
    cmd = [
        "ssh",
        "-o",
        "ConnectTimeout=5",
        host,
        "python3 - <<'PY'\nfrom pathlib import Path\ntext = Path('/Users/radbot/Services/litellm/runtime/.env').read_text()\nfor line in text.splitlines():\n    if line.startswith('LITELLM_MASTER_KEY=') or line.startswith('MASTER_KEY='):\n        print(line.split('=',1)[1])\n        break\nPY",
    ]
    return sh(cmd)


def request(url: str, body: dict, key: str) -> tuple[int | str, str]:
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST")
    req.add_header("Authorization", f"Bearer {key}")
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:
        return "ERR", str(e)


def probe(name: str, url: str, body: dict, key: str, want_group: str | None) -> bool:
    status, text = request(url, body, key)
    ok = False
    actual = ""
    try:
        data = json.loads(text)
        actual = (
            data.get("response", {}).get("metadata", {}).get("model_group")
            or data.get("metadata", {}).get("model_group")
            or data.get("model_group")
            or data.get("model")
            or ""
        )
    except Exception:
        actual = text[:120].replace("\n", " ")
    if isinstance(status, int) and 200 <= status < 300:
        if want_group is None:
            ok = True
        else:
            ok = actual == want_group
    mark = "PASS" if ok else "FAIL"
    print(f"{mark} {name} status={status} actual={actual}")
    return ok


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="http://macmini.lan:4000")
    parser.add_argument("--ssh-host", default="macmini.lan")
    parser.add_argument("--include-disabled", action="store_true")
    args = parser.parse_args()

    key = master_key(args.ssh_host)
    base = args.host.rstrip("/")

    checks = [
        probe(
            "gpt-5.4 responses",
            f"{base}/v1/responses",
            {
                "model": "openai/gpt-5.4",
                "input": [{"role": "user", "content": [{"type": "input_text", "text": "Reply with exactly OK."}]}],
                "stream": False,
                "max_output_tokens": 16,
            },
            key,
            "openai/gpt-5.4",
        ),
        probe(
            "minimax chat",
            f"{base}/v1/chat/completions",
            {
                "model": "minimax-coding-plan/MiniMax-M2.7",
                "messages": [{"role": "user", "content": "Reply with exactly OK."}],
                "max_tokens": 16,
                "stream": False,
            },
            key,
            "minimax-coding-plan/MiniMax-M2.7",
        ),
        probe(
            "bailian chat",
            f"{base}/v1/chat/completions",
            {
                "model": "bailian-coding-plan/qwen3.6-plus",
                "messages": [{"role": "user", "content": "Reply with exactly OK."}],
                "max_tokens": 16,
                "stream": False,
            },
            key,
            "bailian-coding-plan/qwen3.6-plus",
        ),
    ]

    if args.include_disabled:
        checks.append(
            probe(
                "opencode-go chat",
                f"{base}/v1/chat/completions",
                {
                    "model": "opencode-go/kimi-k2.6",
                    "messages": [{"role": "user", "content": "Reply with exactly OK."}],
                    "max_tokens": 16,
                    "stream": False,
                },
                key,
                "opencode-go/kimi-k2.6",
            ),
        )
    else:
        print("SKIP opencode-go chat disabled in authored routing")

    return 0 if all(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
