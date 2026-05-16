#!/usr/bin/env python3
"""Teach LiteLLM about the MiniMax Token Plan highspeed OpenAI-compatible model."""

from __future__ import annotations

from pathlib import Path

ROOTS = [
    Path("/app/litellm"),
    Path("/app/.venv/lib/python3.13/site-packages/litellm"),
]

MARKER = "# Hassoncs custom LiteLLM model-cost entries"
HELPER = r"""

# Hassoncs custom LiteLLM model-cost entries.
def _apply_hassoncs_custom_model_costs(model_cost: dict) -> dict:
    model_cost.setdefault(
        "openai/MiniMax-M2.7-highspeed",
        {
            "input_cost_per_token": 0,
            "output_cost_per_token": 0,
            "litellm_provider": "openai",
            "mode": "chat",
            "supports_function_calling": True,
            "supports_tool_choice": True,
            "supports_reasoning": True,
            "supports_system_messages": True,
            "max_input_tokens": 204800,
            "max_output_tokens": 32768,
        },
    )
    return model_cost
"""

REPLACEMENTS = {
    "return _expand_model_aliases(GetModelCostMap.load_local_model_cost_map())": "return _apply_hassoncs_custom_model_costs(_expand_model_aliases(GetModelCostMap.load_local_model_cost_map()))",
    "return _expand_model_aliases(content)": "return _apply_hassoncs_custom_model_costs(_expand_model_aliases(content))",
}


def patch(path: Path) -> None:
    if not path.exists():
        return
    text = path.read_text()
    if MARKER not in text:
        text = text.replace(
            "\ndef get_model_cost_map(url: str) -> dict:", HELPER + "\n\ndef get_model_cost_map(url: str) -> dict:"
        )
    for old, new in REPLACEMENTS.items():
        text = text.replace(old, new)
    path.write_text(text)


def main() -> None:
    for root in ROOTS:
        patch(root / "litellm_core_utils" / "get_model_cost_map.py")


if __name__ == "__main__":
    main()
