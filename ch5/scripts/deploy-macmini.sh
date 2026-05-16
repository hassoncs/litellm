#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
RUNTIME_DIR="$ROOT/ch5/runtime"
MAC_HOST="${MAC_HOST:-macmini.lan}"
MAC_RUNTIME_DIR="${MAC_RUNTIME_DIR:-/Users/radbot/gt/litellm-runtime}"
PROXMOX_HOST="${PROXMOX_HOST:-root@192.168.1.245}"
LXC_ID="${LXC_ID:-201}"
CONFIG_SRC="${CONFIG_SRC:-$HOME/.config/opencode/litellm-proxy.yaml}"
NORMALIZED_CONFIG="/tmp/litellm-proxy.macmini.yaml"

if [[ ! -f "$CONFIG_SRC" ]]; then
  printf 'missing config source: %s\n' "$CONFIG_SRC" >&2
  exit 1
fi

python3 "$ROOT/ch5/scripts/normalize-config.py" "$CONFIG_SRC" "$NORMALIZED_CONFIG"

"$ROOT/ch5/scripts/bootstrap-macmini.sh"

ssh -o ConnectTimeout=5 "$MAC_HOST" "mkdir -p '$MAC_RUNTIME_DIR'/patches '$MAC_RUNTIME_DIR'/chatgpt-pro"

rsync -az --delete "$RUNTIME_DIR/" "$MAC_HOST:$MAC_RUNTIME_DIR/"
ssh -o ConnectTimeout=5 "$MAC_HOST" "mkdir -p '$MAC_RUNTIME_DIR'/source-overlay/litellm"
rsync -az --delete --exclude='.git' --exclude='tests' --exclude='ui' --exclude='dist' "$ROOT/litellm/" "$MAC_HOST:$MAC_RUNTIME_DIR/source-overlay/litellm/"
rsync -az "$ROOT/model_prices_and_context_window.json" "$MAC_HOST:$MAC_RUNTIME_DIR/source-overlay/model_prices_and_context_window.json"
rsync -az "$NORMALIZED_CONFIG" "$MAC_HOST:$MAC_RUNTIME_DIR/config.yaml"

ssh -o ConnectTimeout=5 "$PROXMOX_HOST" "pct pull $LXC_ID /opt/litellm/.env /tmp/litellm-macmini.env >/dev/null && ls /tmp/litellm-macmini.env >/dev/null"
scp -q -o ConnectTimeout=5 "$PROXMOX_HOST:/tmp/litellm-macmini.env" "/tmp/litellm-macmini.env"
rsync -az "/tmp/litellm-macmini.env" "$MAC_HOST:$MAC_RUNTIME_DIR/.env"

ssh -o ConnectTimeout=5 "$PROXMOX_HOST" "pct exec $LXC_ID -- bash -lc 'tar czf /tmp/litellm-chatgpt-pro.tgz -C /opt/litellm chatgpt-pro'"
ssh -o ConnectTimeout=5 "$PROXMOX_HOST" "pct pull $LXC_ID /tmp/litellm-chatgpt-pro.tgz /tmp/litellm-chatgpt-pro.tgz >/dev/null"
scp -q -o ConnectTimeout=5 "$PROXMOX_HOST:/tmp/litellm-chatgpt-pro.tgz" "/tmp/litellm-chatgpt-pro.tgz"
rsync -az "/tmp/litellm-chatgpt-pro.tgz" "$MAC_HOST:$MAC_RUNTIME_DIR/litellm-chatgpt-pro.tgz"
ssh -o ConnectTimeout=5 "$MAC_HOST" "cd '$MAC_RUNTIME_DIR' && tar xzf litellm-chatgpt-pro.tgz && rm -f litellm-chatgpt-pro.tgz"

ssh -o ConnectTimeout=5 "$MAC_HOST" "cd '$MAC_RUNTIME_DIR' && docker-compose up -d db litellm"
ssh -o ConnectTimeout=5 "$MAC_HOST" "cd '$MAC_RUNTIME_DIR' && docker-compose ps"
