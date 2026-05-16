#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
NAME="${NAME:-mini-litellm}"
HOST="${HOST:-macmini.lan}"
DEST="${DEST:-/Users/radbot/Services/litellm/source-sync/litellm}"

if ! mutagen sync list | grep -q "Name: $NAME"; then
  mutagen sync create \
    --name "$NAME" \
    --mode one-way-safe \
    --ignore-vcs \
    --ignore .venv \
    --ignore tests \
    --ignore ui \
    --ignore docs \
    --ignore enterprise \
    --ignore cookbook \
    --ignore dist \
    --ignore .circleci \
    --ignore .github \
    --ignore ci_cd \
    --ignore db_scripts \
    "$ROOT" \
    "radbot@$HOST:$DEST"
fi

mutagen sync flush "$NAME"
mutagen sync list "$NAME"
