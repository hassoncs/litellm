#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROJECT_FILE="$ROOT_DIR/mutagen.yml"
REMOTE_HOST="${LITELLM_REMOTE_HOST:-radbot@macmini.lan}"
REMOTE_BASE="${LITELLM_REMOTE_BASE:-/Users/radbot/Services/litellm}"
REMOTE_RUNTIME="$REMOTE_BASE/runtime"
REMOTE_SOURCE_SYNC="$REMOTE_BASE/source-sync/litellm"
REMOTE_LAUNCH_AGENT="${LITELLM_REMOTE_LAUNCH_AGENT:-/Users/radbot/Library/LaunchAgents/com.hassoncs.litellm.plist}"
REMOTE_LAUNCH_LABEL="${LITELLM_REMOTE_LAUNCH_LABEL:-com.hassoncs.litellm}"
REMOTE_TUNNEL_LAUNCH_AGENT="${LITELLM_REMOTE_TUNNEL_LAUNCH_AGENT:-/Users/radbot/Library/LaunchAgents/com.hassoncs.litellm-cloudflared.plist}"
REMOTE_TUNNEL_LAUNCH_LABEL="${LITELLM_REMOTE_TUNNEL_LAUNCH_LABEL:-com.hassoncs.litellm-cloudflared}"
SESSION_NAME="${LITELLM_MUTAGEN_SESSION_NAME:-mini-litellm}"
LOCAL_SECRET_FILE="${LITELLM_LOCAL_SECRET_FILE:-$ROOT_DIR/.hush.local}"

required_env=(
  LITELLM_MASTER_KEY
  LITELLM_SALT_KEY
  DATABASE_URL
  LITELLM_LOCAL_MODEL_COST_MAP
  OPENAI_API_KEY
  ANTHROPIC_API_KEY
  OPENROUTER_API_KEY
  BAILIAN_CODING_PLAN_API_KEY
  DARIO_API_KEY
  MINIMAX_CODING_PLAN_API_KEY
  OPENCODE_GO_API_KEY
)

ordered_env=(
  LITELLM_MASTER_KEY
  LITELLM_SALT_KEY
  DATABASE_URL
  STORE_MODEL_IN_DB
  LITELLM_LOCAL_MODEL_COST_MAP
  OPENAI_API_KEY
  ANTHROPIC_API_KEY
  OPENROUTER_API_KEY
  OPENROUTER_API_KEY_FREELOOP_A
  OPENROUTER_API_KEY_FREELOOP_B
  OPENROUTER_API_KEY_FREELOOP_C
  OPENROUTER_API_KEY_FREELOOP_D
  OPENROUTER_API_KEY_FREELOOP_E
  BAILIAN_CODING_PLAN_API_KEY
  DARIO_API_KEY
  LITELLM_CLOUDFLARE_TUNNEL_TOKEN
  MINIMAX_CODING_PLAN_API_KEY
  OPENCODE_GO_API_KEY
  CHATGPT_TOKEN_DIR
)

usage() {
  cat <<'EOF'
Usage: ./scripts/mac-mini-runtime.sh <command>

Commands:
  status         Show Mutagen + remote LiteLLM status
  pull-env       Import the current remote runtime/.env into local .hush.local
  push-env       Render local .hush.local into the remote runtime/.env
  sync-recreate  Terminate duplicate/manual sync sessions and recreate one clean project sync
  restart        Restart the Mac mini LiteLLM LaunchAgent
  reconcile      pull-env if needed, then push-env, sync-recreate, restart, status
EOF
}

install_remote_assets() {
  local tmpdir
  tmpdir="$(mktemp -d)"

  cat >"$tmpdir/run-litellm.sh" <<'EOF'
#!/usr/bin/env zsh
set -euo pipefail

BASE="${LITELLM_REMOTE_BASE:-/Users/radbot/Services/litellm}"
RUNTIME="$BASE/runtime"

cd "$RUNTIME"
set -a
source "$RUNTIME/.env"
set +a

exec "$BASE/.venv/bin/litellm" --host 127.0.0.1 --port 4000 --config "$RUNTIME/config.yaml"
EOF

  cat >"$tmpdir/run-litellm-cloudflared.sh" <<'EOF'
#!/usr/bin/env zsh
set -euo pipefail

BASE="${LITELLM_REMOTE_BASE:-/Users/radbot/Services/litellm}"
RUNTIME="$BASE/runtime"

cd "$RUNTIME"
set -a
source "$RUNTIME/.env"
set +a

TOKEN="${LITELLM_CLOUDFLARE_TUNNEL_TOKEN:-}"
if [[ -z "$TOKEN" ]]; then
  printf '%s\n' 'LITELLM_CLOUDFLARE_TUNNEL_TOKEN is required to run the LiteLLM Cloudflare tunnel.' >&2
  exit 1
fi

if ! command -v cloudflared >/dev/null 2>&1; then
  printf '%s\n' 'cloudflared is not installed on this host.' >&2
  exit 1
fi

exec cloudflared tunnel --no-autoupdate run --token "$TOKEN"
EOF

  cat >"$tmpdir/com.hassoncs.litellm.plist" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.hassoncs.litellm</string>
  <key>ProgramArguments</key>
  <array>
    <string>/Users/radbot/Services/litellm/run-litellm.sh</string>
  </array>
  <key>WorkingDirectory</key>
  <string>/Users/radbot/Services/litellm/runtime</string>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>StandardOutPath</key>
  <string>/Users/radbot/Services/litellm/logs/litellm.out.log</string>
  <key>StandardErrorPath</key>
  <string>/Users/radbot/Services/litellm/logs/litellm.err.log</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key>
    <string>/Users/radbot/Services/litellm/.venv/bin:/opt/homebrew/bin:/opt/homebrew/opt/postgresql@16/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
  </dict>
</dict>
</plist>
EOF

  cat >"$tmpdir/com.hassoncs.litellm-cloudflared.plist" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.hassoncs.litellm-cloudflared</string>
  <key>ProgramArguments</key>
  <array>
    <string>/Users/radbot/Services/litellm/run-litellm-cloudflared.sh</string>
  </array>
  <key>WorkingDirectory</key>
  <string>/Users/radbot/Services/litellm/runtime</string>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>StandardOutPath</key>
  <string>/Users/radbot/Services/litellm/logs/litellm-cloudflared.out.log</string>
  <key>StandardErrorPath</key>
  <string>/Users/radbot/Services/litellm/logs/litellm-cloudflared.err.log</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key>
    <string>/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
  </dict>
</dict>
</plist>
EOF

  ssh_remote "mkdir -p '$REMOTE_BASE' '$REMOTE_RUNTIME' '$REMOTE_BASE/logs' '/Users/radbot/Library/LaunchAgents'"
  scp -q "$tmpdir/run-litellm.sh" "$REMOTE_HOST:$REMOTE_BASE/run-litellm.sh"
  scp -q "$tmpdir/run-litellm-cloudflared.sh" "$REMOTE_HOST:$REMOTE_BASE/run-litellm-cloudflared.sh"
  scp -q "$tmpdir/com.hassoncs.litellm.plist" "$REMOTE_HOST:$REMOTE_LAUNCH_AGENT"
  scp -q "$tmpdir/com.hassoncs.litellm-cloudflared.plist" "$REMOTE_HOST:$REMOTE_TUNNEL_LAUNCH_AGENT"
  ssh_remote "chmod 700 '$REMOTE_BASE/run-litellm.sh' '$REMOTE_BASE/run-litellm-cloudflared.sh' && chmod 644 '$REMOTE_LAUNCH_AGENT' '$REMOTE_TUNNEL_LAUNCH_AGENT'"
  rm -rf "$tmpdir"
}

ssh_remote() {
  ssh -o BatchMode=yes "$REMOTE_HOST" "$@"
}

project_mutagen() {
  mutagen project "$@" -f "$PROJECT_FILE"
}

session_ids_by_name() {
  mutagen sync list | awk -v name="$SESSION_NAME" '
    $1 == "Name:" { current = $2; next }
    $1 == "Identifier:" && current == name { print $2 }
  '
}

backup_file_if_present() {
  local path="$1"
  if [[ -f "$path" ]]; then
    cp "$path" "$path.bak-$(date +%Y%m%dT%H%M%S)"
  fi
}

pull_env() {
  local target="$ROOT_DIR/.hush.local"
  local tmp
  tmp="$(mktemp)"
  chmod 600 "$tmp"
  ssh_remote "cat '$REMOTE_RUNTIME/.env'" >"$tmp"
  backup_file_if_present "$target"
  mv "$tmp" "$target"
  chmod 600 "$target"
  printf 'Imported remote runtime/.env into %s\n' "$target"
}

render_env() {
  local rendered
  rendered="$(mktemp)"

  if [[ ! -f "$LOCAL_SECRET_FILE" ]]; then
    printf 'Missing local secret file: %s\n' "$LOCAL_SECRET_FILE" >&2
    rm -f "$rendered"
    exit 1
  fi

  python3 - "$LOCAL_SECRET_FILE" "$rendered" <<'PY'
from pathlib import Path
import sys

raw_path = Path(sys.argv[1])
rendered_path = Path(sys.argv[2])

required = [
    "LITELLM_MASTER_KEY",
    "LITELLM_SALT_KEY",
    "DATABASE_URL",
    "LITELLM_LOCAL_MODEL_COST_MAP",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "OPENROUTER_API_KEY",
    "BAILIAN_CODING_PLAN_API_KEY",
    "DARIO_API_KEY",
    "MINIMAX_CODING_PLAN_API_KEY",
    "OPENCODE_GO_API_KEY",
]

ordered = [
    "LITELLM_MASTER_KEY",
    "LITELLM_SALT_KEY",
    "DATABASE_URL",
    "STORE_MODEL_IN_DB",
    "LITELLM_LOCAL_MODEL_COST_MAP",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "OPENROUTER_API_KEY",
    "OPENROUTER_API_KEY_FREELOOP_A",
    "OPENROUTER_API_KEY_FREELOOP_B",
    "OPENROUTER_API_KEY_FREELOOP_C",
    "OPENROUTER_API_KEY_FREELOOP_D",
    "OPENROUTER_API_KEY_FREELOOP_E",
    "BAILIAN_CODING_PLAN_API_KEY",
    "DARIO_API_KEY",
    "LITELLM_CLOUDFLARE_TUNNEL_TOKEN",
    "MINIMAX_CODING_PLAN_API_KEY",
    "OPENCODE_GO_API_KEY",
    "CHATGPT_TOKEN_DIR",
]

defaults = {
    "STORE_MODEL_IN_DB": "False",
    "LITELLM_LOCAL_MODEL_COST_MAP": "True",
    "CHATGPT_TOKEN_DIR": "/Users/radbot/Services/litellm/runtime/chatgpt-pro",
}

env = {}
for line in raw_path.read_text().splitlines():
    if "=" not in line:
        continue
    key, value = line.split("=", 1)
    env[key] = value

missing = [key for key in required if not env.get(key)]
if missing:
    print("Missing required runtime secrets: " + ", ".join(missing), file=sys.stderr)
    sys.exit(1)

lines = []
for key in ordered:
    value = env.get(key, defaults.get(key))
    if value is None or value == "":
        continue
    lines.append(f"{key}={value}")

rendered_path.write_text("\n".join(lines) + "\n")
PY

  cat "$rendered"
  rm -f "$rendered"
}

push_env() {
  local tmp
  tmp="$(mktemp)"
  render_env >"$tmp"
  ssh_remote "mkdir -p '$REMOTE_RUNTIME'"
  scp -q "$tmp" "$REMOTE_HOST:$REMOTE_RUNTIME/.env.codex-new"
  ssh_remote "chmod 600 '$REMOTE_RUNTIME/.env.codex-new' && mv '$REMOTE_RUNTIME/.env.codex-new' '$REMOTE_RUNTIME/.env'"
  printf 'Pushed Hush-rendered runtime env to %s:%s/.env\n' "$REMOTE_HOST" "$REMOTE_RUNTIME"
  rm -f "$tmp"
}

sync_recreate() {
  local id
  while read -r id; do
    [[ -z "$id" ]] && continue
    mutagen sync terminate "$id" >/dev/null
  done < <(session_ids_by_name)

  project_mutagen terminate >/dev/null 2>&1 || true
  ssh_remote "rm -rf '$REMOTE_SOURCE_SYNC' && mkdir -p '$REMOTE_BASE/source-sync'"
  project_mutagen start
  project_mutagen flush
}

restart_runtime() {
  install_remote_assets
  ssh_remote "
    set -euo pipefail
    uid=\$(id -u)
    label='$REMOTE_LAUNCH_LABEL'
    plist='$REMOTE_LAUNCH_AGENT'
    tunnel_label='$REMOTE_TUNNEL_LAUNCH_LABEL'
    tunnel_plist='$REMOTE_TUNNEL_LAUNCH_AGENT'
    tunnel_enabled=0
    domain=\"gui/\$uid\"
    service=\"\$domain/\$label\"
    tunnel_service=\"\$domain/\$tunnel_label\"

    if ! launchctl print \"\$service\" >/dev/null 2>&1; then
      if [[ ! -f \"\$plist\" ]]; then
        echo \"Missing LaunchAgent plist: \$plist\" >&2
        exit 1
      fi
      launchctl bootstrap \"\$domain\" \"\$plist\"
      launchctl enable \"\$service\" || true
    fi

    launchctl kickstart -k \"\$service\"

    if grep -q '^LITELLM_CLOUDFLARE_TUNNEL_TOKEN=' '$REMOTE_RUNTIME/.env'; then
      tunnel_enabled=1
      if ! launchctl print \"\$tunnel_service\" >/dev/null 2>&1; then
        if [[ ! -f \"\$tunnel_plist\" ]]; then
          echo \"Missing LaunchAgent plist: \$tunnel_plist\" >&2
          exit 1
        fi
        launchctl bootstrap \"\$domain\" \"\$tunnel_plist\"
        launchctl enable \"\$tunnel_service\" || true
      fi
      launchctl kickstart -k \"\$tunnel_service\"
    elif launchctl print \"\$tunnel_service\" >/dev/null 2>&1; then
      launchctl bootout \"\$tunnel_service\" || true
    fi
  "
}

status() {
  echo "== Mutagen project =="
  project_mutagen list || true
  echo
  echo "== Remote service =="
  ssh_remote "
    service=\"gui/\$(id -u)/$REMOTE_LAUNCH_LABEL\"
    tunnel_service=\"gui/\$(id -u)/$REMOTE_TUNNEL_LAUNCH_LABEL\"
    launchctl print \"\$service\" 2>/dev/null | sed -n '1,80p' || {
      echo \"\$service is not loaded\"
      echo \"Run ./scripts/mac-mini-runtime.sh restart to bootstrap it.\"
    }
    echo
    launchctl print \"\$tunnel_service\" 2>/dev/null | sed -n '1,60p' || {
      echo \"\$tunnel_service is not loaded\"
    }
  "
  echo
  echo "== Remote listeners =="
  ssh_remote "lsof -nP -iTCP:4000 -sTCP:LISTEN 2>/dev/null | sed -n '1,20p'"
  echo
  echo "== Cloudflared =="
  ssh_remote "pgrep -fal cloudflared || true"
  echo
  echo "== Local Hush inputs =="
  if [[ -f "$LOCAL_SECRET_FILE" ]]; then
    ls -l "$LOCAL_SECRET_FILE"
  else
    printf '%s is missing\n' "$LOCAL_SECRET_FILE"
  fi
}

reconcile() {
  if [[ ! -f "$LOCAL_SECRET_FILE" ]]; then
    pull_env
  fi
  push_env
  sync_recreate
  restart_runtime
  status
}

main() {
  local command="${1:-}"
  case "$command" in
    status)
      status
      ;;
    pull-env)
      pull_env
      ;;
    push-env)
      push_env
      ;;
    sync-recreate)
      sync_recreate
      ;;
    restart)
      restart_runtime
      ;;
    reconcile)
      reconcile
      ;;
    *)
      usage
      exit 1
      ;;
  esac
}

main "$@"
