#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path


def drop_model_blocks(text: str, prefix: str) -> str:
    out: list[str] = []
    block: list[str] = []
    for line in text.splitlines():
        if line.startswith("  - litellm_params:"):
            if block:
                body = "\n".join(block)
                if f"model_name: {prefix}" not in body:
                    out.extend(block)
            block = [line]
            continue
        if block:
            block.append(line)
            continue
        out.append(line)
    if block:
        body = "\n".join(block)
        if f"model_name: {prefix}" not in body:
            out.extend(block)
    return "\n".join(out) + "\n"


def main() -> int:
    if len(sys.argv) != 3:
        print("usage: normalize-config.py SRC DST", file=sys.stderr)
        return 2
    src = Path(sys.argv[1])
    dst = Path(sys.argv[2])
    text = src.read_text()
    text = text.replace("      model: qwen3.6-plus", "      model: openai/qwen3.6-plus")
    text = text.replace("      base_model: qwen3.5-plus-tiered-shadow", "      base_model: qwen3.6-plus")
    # DO NOT add bailian-qwen3.6-plus:config id — that creates a DB row with
    # different credentials that 401s, causing silent fallback to OpenRouter/Kimi.
    text = text.replace(
        "      output_cost_per_token: 0.00000172",
        "      max_input_tokens: 1048576\n      max_output_tokens: 16384\n      mode: chat\n      key: qwen3.6-plus\n      output_cost_per_token: 0.00000172",
        1,
    )
    text = text.replace("\n        - opencode-go/kimi-k2.6", "")
    text = text.replace("\n        - opencode-go/qwen3.6-plus", "")
    text = text.replace("\n        - opencode-go/deepseek-v4-flash", "")
    text = drop_model_blocks(text, "opencode-go/")
    text = text.replace("http://litellm.town.lan/v1", "http://macmini.lan:4000/v1")
    dst.write_text(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
