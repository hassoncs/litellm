#!/usr/bin/env bash
set -euo pipefail

SESSION="${SESSION:-litellm-source-macmini}"
REMOTE_HOST="${REMOTE_HOST:-radbot@192.168.1.46}"
REMOTE_DIR="${REMOTE_DIR:-/Users/radbot/Services/litellm/source-sync/litellm}"
SERVICE_BASE="${SERVICE_BASE:-/Users/radbot/Services/litellm}"
DELL_HOST="${DELL_HOST:-root@192.168.1.201}"
LABEL="${LABEL:-com.hassoncs.litellm}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

ssh_remote() {
  ssh -o BatchMode=yes -o ConnectTimeout=5 "$REMOTE_HOST" "$@"
}

ssh_dell() {
  ssh -o BatchMode=yes -o ConnectTimeout=5 "$DELL_HOST" "$@"
}

session_exists() {
  mutagen sync list "$SESSION" >/dev/null 2>&1
}

status_cmd() {
  if session_exists; then
    mutagen sync list "$SESSION"
  else
    echo "No Mutagen session found: $SESSION"
  fi

  ssh_remote "python3 - <<'PY'
from pathlib import Path
import subprocess

service_dir = Path('${SERVICE_BASE}')
run_env = service_dir / 'runtime' / '.env'

print('service_dir', service_dir)
print('runtime_env_exists', run_env.exists())

proc = subprocess.run(['ps', '-Ao', 'pid=,command='], capture_output=True, text=True)
print('litellm_processes')
lines = []
for line in proc.stdout.splitlines():
    if '/Services/litellm/' in line:
        lines.append(line)
print('\\n'.join(lines) or '(none)')

proc = subprocess.run(['launchctl', 'list'], capture_output=True, text=True)
matches = [line for line in proc.stdout.splitlines() if '${LABEL}' in line]
print('launchctl')
print('\\n'.join(matches) or '(not loaded)')
PY"
}

route_cmd() {
  ssh_dell "python3 - <<'PY'
from pathlib import Path
path = Path('/etc/caddy/conf.d/litellm.town.lan.conf')
print(path)
print(path.read_text() if path.exists() else 'MISSING')
PY"
}

env_keys_cmd() {
  ssh_remote "python3 - <<'PY'
from pathlib import Path
path = Path('${SERVICE_BASE}/runtime/.env')
if not path.exists():
    raise SystemExit('missing runtime env')
for line in path.read_text().splitlines():
    if not line or line.lstrip().startswith('#') or '=' not in line:
        continue
    print(line.split('=', 1)[0])
PY"
}

health_cmd() {
  ssh_remote "python3 - <<'PY'
import urllib.request

with urllib.request.urlopen('http://127.0.0.1:4000/health/liveliness', timeout=5) as response:
    print('status', response.status)
    print(response.read().decode('utf-8', 'replace'))
PY"
}

logs_cmd() {
  local lines="${1:-160}"
  ssh_remote "python3 - <<'PY'
from pathlib import Path

lines = int('${lines}')
for path in [
    Path('${SERVICE_BASE}/logs/litellm.out.log'),
    Path('${SERVICE_BASE}/logs/litellm.err.log'),
]:
    print(f'--- {path} ---')
    if not path.exists():
        print('MISSING')
        continue
    text = path.read_text(errors='replace').splitlines()
    for line in text[-lines:]:
        if any(token in line for token in ['sk-', 'Bearer ', 'api_key', 'API_KEY', 'SECRET', 'PASSWORD', 'TOKEN']):
            print('[REDACTED SENSITIVE LOG LINE]')
        else:
            print(line)
PY"
}

smoke_cmd() {
  local model="${1:-minimax-coding-plan/MiniMax-M2.7}"
  ssh_remote "python3 - <<'PY'
import json
from pathlib import Path
from urllib import request

env_path = Path('${SERVICE_BASE}/runtime/.env')
master_key = None
for line in env_path.read_text().splitlines():
    if line.startswith('LITELLM_MASTER_KEY='):
        master_key = line.split('=', 1)[1]
        break
if not master_key:
    raise SystemExit('missing LITELLM_MASTER_KEY')

payload = {
    'model': '${model}',
    'messages': [{'role': 'user', 'content': 'Reply with exactly OK.'}],
}
req = request.Request(
    'http://127.0.0.1:4000/v1/chat/completions',
    data=json.dumps(payload).encode('utf-8'),
    headers={
        'Authorization': f'Bearer {master_key}',
        'Content-Type': 'application/json',
    },
    method='POST',
)
with request.urlopen(req, timeout=40) as response:
    body = json.loads(response.read().decode('utf-8'))
    message = ((body.get('choices') or [{}])[0].get('message') or {}).get('content', '')
    print('status', response.status)
    print('model', body.get('model'))
    print('content', message.strip())
PY"
}

usage() {
  cat >&2 <<'EOF'
usage: scripts/macmini-source-sync.sh COMMAND [args]

commands:
  create
  status
  flush
  pause
  resume
  terminate
  remote-check
  route
  env-keys
  restart
  health
  logs [lines]
  smoke [model]
  deploy
EOF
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
    status_cmd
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
    ssh_remote "test -f '$REMOTE_DIR/litellm/llms/chatgpt/responses/transformation.py' && test -f '$REMOTE_DIR/model_prices_and_context_window.json' && test -f '$REMOTE_DIR/litellm/model_prices_and_context_window_backup.json' && echo ok"
    ;;
  route)
    route_cmd
    ;;
  env-keys)
    env_keys_cmd
    ;;
  restart)
    ssh_remote "launchctl kickstart -k gui/\$(id -u)/${LABEL}"
    ;;
  health)
    health_cmd
    ;;
  logs)
    logs_cmd "${2:-160}"
    ;;
  smoke)
    smoke_cmd "${2:-minimax-coding-plan/MiniMax-M2.7}"
    ;;
  deploy)
    "$0" flush
    "$0" remote-check
    "$0" restart
    "$0" health
    ;;
  *)
    usage
    exit 2
    ;;
esac
