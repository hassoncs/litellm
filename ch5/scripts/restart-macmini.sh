#!/usr/bin/env bash
set -euo pipefail

HOST="${HOST:-macmini.lan}"

ssh -o ConnectTimeout=5 "$HOST" "launchctl kickstart -k gui/\$(id -u)/com.hassoncs.litellm && launchctl print gui/\$(id -u)/com.hassoncs.litellm | sed -n '1,80p'"
