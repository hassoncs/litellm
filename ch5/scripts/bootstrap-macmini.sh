#!/usr/bin/env bash
set -euo pipefail

HOST="${HOST:-macmini.lan}"
CPU="${CPU:-4}"
MEMORY="${MEMORY:-8}"
DISK="${DISK:-80}"

ssh -o ConnectTimeout=5 "$HOST" "command -v brew >/dev/null"
ssh -o ConnectTimeout=5 "$HOST" "brew list colima >/dev/null 2>&1 || brew install colima docker docker-compose"
ssh -o ConnectTimeout=5 "$HOST" "mkdir -p ~/gt/litellm-runtime ~/gt/litellm"
ssh -o ConnectTimeout=5 "$HOST" "colima status >/dev/null 2>&1 || colima start --cpu $CPU --memory $MEMORY --disk $DISK" 
ssh -o ConnectTimeout=5 "$HOST" "docker info >/dev/null"
