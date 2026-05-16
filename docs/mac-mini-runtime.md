# Mac Mini Runtime

This repo is the source authority for the Mac mini LiteLLM runtime.

## Layout

- Local source: this checkout
- Remote source mirror: `/Users/radbot/Services/litellm/source-sync/litellm`
- Remote runtime state: `/Users/radbot/Services/litellm/runtime`
- Remote LaunchAgent: `com.hassoncs.litellm`
- Remote ChatGPT OAuth files: `/Users/radbot/Services/litellm/runtime/chatgpt-pro`

## Mutagen

- Use exactly one project-managed Mutagen session: `mini-litellm`
- Session mode is `one-way-replica`
- Project file: `mutagen.yml`
- Primary operator command:

```bash
./scripts/mac-mini-runtime.sh sync-recreate
```

`one-way-safe` is the wrong mode here because it preserves remote drift and turns
the Mac mini mirror into a conflict sink. This source mirror should be local
authoritative.

## Secrets

- Local source of truth: `.hush.local` plus `hush.yaml`
- Remote LaunchAgent input: `/Users/radbot/Services/litellm/runtime/.env`
- Humans should edit `.hush.local`, not the remote `.env`
- Use `./scripts/mac-mini-runtime.sh push-env` to render `.hush.local` into the
  remote `.env`
- Use `./scripts/mac-mini-runtime.sh pull-env` once to migrate the existing
  remote `.env` into `.hush.local`

This keeps the Mac mini service compatible with a simple `source .env` startup
while making Hush the long-term local operator surface.

`LITELLM_LOCAL_MODEL_COST_MAP=True` is intentional. The deployed ChatGPT OAuth
routes depend on checked-in model metadata for internal `chatgpt/*` backend
names, while callers continue to use public `openai/*` and bare `gpt-*` aliases.

## Day-to-day

```bash
./scripts/mac-mini-runtime.sh status
./scripts/mac-mini-runtime.sh push-env
./scripts/mac-mini-runtime.sh restart
./scripts/mac-mini-runtime.sh reconcile
```

## OAuth Pooling

- `openai/gpt-*` routes are backed by the three ChatGPT OAuth files
- Slot refresh stays in `~/gt/oh_my_opencode/mayor/rig/script/litellm-refresh-chatgpt-oauth.py`
- Runtime env sync does not replace the token JSON files; those remain a separate
  auth maintenance surface
