#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SRC="${1:-$HOME/.config/opencode/litellm-proxy.yaml}"
DST="$ROOT/ch5/runtime/config.yaml"

python3 "$ROOT/ch5/scripts/normalize-config.py" "$SRC" "$DST"
printf 'wrote %s\n' "$DST"
