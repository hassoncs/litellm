#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
HOST="${HOST:-macmini.lan}"
REMOTE_RUNTIME="${REMOTE_RUNTIME:-/Users/radbot/Services/litellm/runtime}"

bash "$ROOT/ch5/scripts/build-config.sh"
bash "$ROOT/ch5/scripts/sync-macmini.sh"

rsync -az "$ROOT/ch5/runtime/config.yaml" "$HOST:$REMOTE_RUNTIME/config.yaml"

ssh -o ConnectTimeout=5 "$HOST" "test -f '$REMOTE_RUNTIME/.env'"
bash "$ROOT/ch5/scripts/restart-macmini.sh"
