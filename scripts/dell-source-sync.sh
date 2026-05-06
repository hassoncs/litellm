#!/usr/bin/env bash
set -euo pipefail

SESSION="${SESSION:-litellm-source-dell}"
REMOTE="${REMOTE:-root@192.168.1.201:/opt/litellm/source-sync/litellm}"
REMOTE_HOST="${REMOTE_HOST:-root@192.168.1.201}"
REMOTE_DIR="${REMOTE_DIR:-/opt/litellm/source-sync/litellm}"
OVERLAY_DIR="${OVERLAY_DIR:-/opt/litellm/source-overlay}"
SSH_KEY="${SSH_KEY:-$HOME/.ssh/id_ed25519}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

ssh_remote() {
  ssh -o ConnectTimeout=5 -i "$SSH_KEY" "$REMOTE_HOST" "$@"
}

session_exists() {
  mutagen sync list "$SESSION" >/dev/null 2>&1
}

case "${1:-}" in
  create)
    ssh_remote "mkdir -p '$REMOTE_DIR'"
    if session_exists; then
      echo "Mutagen session already exists: $SESSION"
      exit 0
    fi
    mutagen sync create \
      --name="$SESSION" \
      --sync-mode=one-way-safe \
      --ignore-vcs \
      --ignore=".venv" \
      --ignore="venv" \
      --ignore="node_modules" \
      --ignore="ui/litellm-dashboard/node_modules" \
      --ignore="__pycache__" \
      --ignore="*.pyc" \
      --ignore="dist" \
      --ignore="build" \
      --ignore=".next" \
      --ignore=".turbo" \
      --ignore=".pytest_cache" \
      --ignore=".mypy_cache" \
      --ignore=".ruff_cache" \
      "$REPO_ROOT" \
      "$REMOTE"
    ;;
  status)
    if session_exists; then
      mutagen sync list "$SESSION"
    else
      echo "No Mutagen session found: $SESSION"
    fi
    ;;
  flush)
    mutagen sync flush "$SESSION"
    ;;
  pause)
    mutagen sync pause "$SESSION"
    ;;
  resume)
    mutagen sync resume "$SESSION"
    ;;
  terminate)
    mutagen sync terminate "$SESSION"
    ;;
  install-compose-override)
    ssh_remote "cat > /opt/litellm/docker-compose.override.yml" <<'YAML'
services:
  litellm:
    command: ["litellm --config=/app/config.yaml --port 4000"]
    volumes:
      - ./config.yaml:/app/config.yaml:ro
      - ./chatgpt-pro:/app/chatgpt-pro
      - ./patches:/app/patches:ro
      - ./source-overlay/litellm:/app/.venv/lib/python3.13/site-packages/litellm:ro
      - ./source-overlay/model_prices_and_context_window.json:/app/model_prices_and_context_window.json:ro
YAML
    ;;
  refresh-overlay)
    ssh_remote "cd /opt/litellm && \
      rm -rf '$OVERLAY_DIR.tmp' && mkdir -p '$OVERLAY_DIR.tmp' && \
      cid=\$(docker create docker.litellm.ai/berriai/litellm:main-stable) && \
      docker cp \"\$cid:/app/.venv/lib/python3.13/site-packages/litellm\" '$OVERLAY_DIR.tmp/' && \
      docker rm \"\$cid\" >/dev/null && \
      rsync -a --delete \
        --exclude='/proxy/' \
        --exclude='/proxy/**' \
        --exclude='/llms/litellm_proxy/' \
        --exclude='/llms/litellm_proxy/**' \
        --exclude='__pycache__/' \
        --exclude='__pycache__/**' \
        --exclude='*.pyc' \
        '$REMOTE_DIR/litellm/' '$OVERLAY_DIR.tmp/litellm/' && \
      cp '$REMOTE_DIR/model_prices_and_context_window.json' '$OVERLAY_DIR.tmp/model_prices_and_context_window.json' && \
      rm -rf '$OVERLAY_DIR' && mv '$OVERLAY_DIR.tmp' '$OVERLAY_DIR'"
    ;;
  deploy)
    "$0" flush
    "$0" refresh-overlay
    "$0" install-compose-override
    "$0" recreate
    ;;
  restart)
    ssh_remote "cd /opt/litellm && docker compose restart litellm"
    ;;
  recreate)
    ssh_remote "cd /opt/litellm && docker compose up -d --force-recreate litellm"
    ;;
  logs)
    lines="${2:-160}"
    ssh_remote "cd /opt/litellm && docker compose logs --tail='$lines' litellm"
    ;;
  remote-check)
    ssh_remote "test -f '$REMOTE_DIR/litellm/llms/chatgpt/responses/transformation.py' && test -f '$REMOTE_DIR/model_prices_and_context_window.json' && echo ok"
    ;;
  *)
    cat >&2 <<EOF
usage: scripts/dell-source-sync.sh COMMAND

commands:
  create
  status
  flush
  pause
  resume
  terminate
  install-compose-override
  refresh-overlay
  deploy
  restart
  recreate
  logs [lines]
  remote-check
EOF
    exit 2
    ;;
esac
