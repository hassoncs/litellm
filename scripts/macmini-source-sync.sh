#!/usr/bin/env bash
set -euo pipefail

SESSION="${SESSION:-litellm-source-macmini}"
REMOTE_HOST="${REMOTE_HOST:-radbot@192.168.1.46}"
REMOTE_DIR="${REMOTE_DIR:-/Users/radbot/Services/litellm/source-sync/litellm}"
SERVICE_BASE="${SERVICE_BASE:-/Users/radbot/Services/litellm}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

ssh_remote() {
  ssh -o ConnectTimeout=5 "$REMOTE_HOST" "$@"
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
      "$REMOTE_HOST:$REMOTE_DIR"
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
  remote-check)
    ssh_remote "test -f '$REMOTE_DIR/litellm/llms/chatgpt/responses/transformation.py' && \
      test -f '$REMOTE_DIR/model_prices_and_context_window.json' && \
      test -f '$REMOTE_DIR/litellm/model_prices_and_context_window_backup.json' && \
      echo ok"
    ;;
  restart)
    ssh_remote "launchctl kickstart -k gui/\\$(id -u)/com.hassoncs.litellm"
    ;;
  health)
    ssh_remote "curl -fsS --max-time 5 http://127.0.0.1:4000/health/liveliness >/dev/null && echo ok"
    ;;
  logs)
    lines="${2:-160}"
    ssh_remote "tail -n '$lines' '$SERVICE_BASE/logs/litellm.err.log' '$SERVICE_BASE/logs/litellm.out.log' 2>/dev/null || true"
    ;;
  deploy)
    "$0" flush
    "$0" remote-check
    "$0" restart
    "$0" health
    ;;
  *)
    cat >&2 <<EOF
usage: scripts/macmini-source-sync.sh COMMAND

commands:
  create
  status
  flush
  pause
  resume
  terminate
  remote-check
  restart
  health
  logs [lines]
  deploy
EOF
    exit 2
    ;;
esac
