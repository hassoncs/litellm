# Mac Mini LiteLLM Runbook

## Active host

- Public hostname: `http://litellm.town.lan`
- Current public route lives on Dell Caddy: `/etc/caddy/conf.d/litellm.town.lan.conf`
- Current upstream target: `192.168.1.46:4000`
- Active LiteLLM process runs on the Mac mini as launch agent `com.hassoncs.litellm`
- Service root on Mac mini: `/Users/radbot/Services/litellm`
- Runtime config dir: `/Users/radbot/Services/litellm/runtime`
- Logs: `/Users/radbot/Services/litellm/logs/litellm.out.log`, `/Users/radbot/Services/litellm/logs/litellm.err.log`

## What is actually running

- Entry script: `/Users/radbot/Services/litellm/run-litellm.sh`
- Launch command: `litellm --host 0.0.0.0 --port 4000 --config /Users/radbot/Services/litellm/runtime/config.yaml`
- Runtime env file: `/Users/radbot/Services/litellm/runtime/.env`
- Source bundle: `/Users/radbot/Services/litellm/source-sync/litellm`

## Current state found during migration lane

- Dell LiteLLM container `litellm-litellm-1` is no longer serving traffic and was found exited.
- Dell `config.yaml` and Mac mini `runtime/config.yaml` matched byte-for-byte.
- Mac mini `127.0.0.1:4000/health/liveliness` returned `200`.
- Public `http://litellm.town.lan/health/liveliness` returned `200` from Caddy.
- Public `GET /v1/models` returned the expected `401` shape without a valid `sk-...` key.
- Mac mini logs showed active Dell-origin traffic against `/v1/chat/completions` and `/v1/responses`.
- Public MiniMax smoke passed with `minimax-coding-plan/MiniMax-M2.7` returning `OK`.
- Public GPT mini smoke currently succeeds only via fallback: `openai/gpt-5.4-mini` resolved to `openrouter/qwen/qwen3.6-plus` during verification.

## Safe operator commands

Use the repo helper from this repo root:

```bash
bash scripts/macmini-source-sync.sh status
bash scripts/macmini-source-sync.sh route
bash scripts/macmini-source-sync.sh health
bash scripts/macmini-source-sync.sh smoke
bash scripts/macmini-source-sync.sh logs 120
```

Restart the live Mac mini service:

```bash
bash scripts/macmini-source-sync.sh restart
```

## Known sharp edges

- The public cutover already happened at the Caddy layer on Dell. Do not assume Dell Docker is still primary.
- The old Dell Docker deployment still has `/opt/litellm` config and database artifacts, but the public route now points to the Mac mini.
- `chatgpt_auth_file` entries are present in the live config. Preserve them on any future config regeneration.
- Historical log noise showed `TableNotFoundError` during earlier Mac mini startup. Re-check current `litellm.err.log` before treating that as a live regression.
- Historical log noise also showed repeated `/model/update` failures for config-backed models. If CAUT pressure sync needs live mutations, it must not assume config-defined models are DB-editable.
- A `200` from `/v1/responses` is not enough to prove GPT health. Check returned `metadata.model_group` and confirm it is not falling through to OpenRouter Qwen.

## Rollback to Dell

If the Mac mini fails and Dell must serve again:

1. On Dell, restore the LiteLLM container:

```bash
ssh root@192.168.1.201 'cd /opt/litellm && docker compose up -d litellm'
```

2. Change the Dell Caddy route back to local Docker on Dell:

```text
reverse_proxy 127.0.0.1:4000
```

3. Reload Caddy on Dell.
4. Re-run:

```bash
curl -sS http://litellm.town.lan/health/liveliness
bash scripts/macmini-source-sync.sh route
```

## Future cleanup

- If Mac mini remains canonical, replace Dell-specific naming in helpers and docs with neutral `active-litellm` wording.
- If CAUT pressure sync must keep mutating limits, move the active deployment to DB-backed models or update the pressure sync path to skip config-only models cleanly.
