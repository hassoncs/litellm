# LiteLLM on Fly.io — Deployment Spike

**Date**: 2026-05-14
**Context**: Firefly project — unified LLM gateway for friends/family sharing OpenAI, MiniMax, Bailian keys
**Repo**: `gt/litellm/mayor/rig` (LiteLLM fork)

---

## TL;DR

LiteLLM runs on Fly.io. No custom Dockerfile needed. Use `ghcr.io/berriai/litellm:main-stable`. **Critical fix**: set `HOST=""` (empty string) for dual-stack IPv4/IPv6 binding — Fly.io internal networking is IPv6.

---

## Architecture

```
litellm-firefly (Fly App)          firefly-db (Fly Postgres)
  shared-cpu-2x, 2GB                shared-cpu-2x, 2GB, 10GB volume
  ghcr.io/berriai/litellm:           $38/mo
  main-stable
  $4.15/mo
```

Redis optional (only needed for 2+ LiteLLM instances sharing rate-limit state).

---

## fly.toml

```toml
app = 'litellm-firefly'
primary_region = 'iad'

[build]
  image = 'ghcr.io/berriai/litellm:main-stable'

[env]
  PORT = '4000'
  HOST = ''                    # CRITICAL: empty string = dual-stack binding
  LITELLM_TELEMETRY = 'False'
  STORE_MODEL_IN_DB = 'True'

[http_service]
  internal_port = 4000
  force_https = true
  auto_stop_machines = false
  auto_start_machines = true
  min_machines_running = 1

  [[http_service.checks]]
    interval = '15s'
    timeout = '10s'
    grace_period = '30s'
    method = 'GET'
    path = '/health/liveliness'
    protocol = 'http'

[[vm]]
  size = 'shared-cpu-2x'
  memory = '2gb'
```

---

## Deploy Commands

```bash
# 1. Create app
fly launch --name litellm-firefly --region iad --no-deploy

# 2. Set secrets
fly secrets set LITELLM_MASTER_KEY="sk-$(openssl rand -hex 16)"
fly secrets set HOST=""
fly secrets set OPENAI_API_KEY="sk-..."
fly secrets set MINIMAX_API_KEY="..."

# 3. Create + attach Postgres
fly postgres create --name firefly-db --region iad --vm-size shared-cpu-2x --volume-size 10
fly postgres attach --app litellm-firefly firefly-db

# 4. (Optional) Redis for multi-instance
fly redis create --name firefly-redis --region iad

# 5. Deploy
fly deploy --image ghcr.io/berriai/litellm:main-stable

# 6. Verify
curl https://litellm-firefly.fly.dev/health/liveliness
```

---

## Known Gotcha — HOST="" Is Required

Fly.io internal networking is **IPv6**. LiteLLM defaults to `HOST=0.0.0.0` (IPv4-only), which causes:
- Health checks to fail silently
- Private networking to Postgres/Redis to break

**Fix**: `fly secrets set HOST=""` — empty string makes uvicorn bind dual-stack (all interfaces).
Source: [GitHub issue #9563](https://github.com/BerriAI/litellm/issues/9563).

---

## Config — env-only vs. config.yaml

**Simpler (env-only)**: Set provider API keys as secrets. LiteLLM auto-exposes models with configured keys. Create virtual keys via admin UI at `/ui`.

**With config.yaml**: Mount via volume. Needed only if you want routing/fallbacks, custom model aliases, or litellm_settings.

For friends/family sharing: **env-only first**.

---

## Cost

| Component | Spec | $/mo |
|---|---|---|
| LiteLLM app | shared-cpu-2x, 2GB | $4.15 |
| Fly Postgres | shared-cpu-2x, 2GB, 10GB | $38.00 |
| Fly Redis (Upstash) | free tier | $0 |
| **Total** | | **~$42/mo** |

With external PostgreSQL (Neon free tier): **~$4/mo**.

---

## Scale Path

```
1x shared-cpu-2x, 2GB     →  ~400 RPS, $4.15/mo
2x instances + Redis       →  ~800 RPS, ~$10/mo
3x + Postgres read replica →  ~1K RPS, ~$60/mo
```

Proxy bottleneck is upstream provider latency, not CPU. LiteLLM adds ~3.25ms overhead.

---

## Key Links

- LiteLLM docs (deployment/fly-io): `docs.litellm.ai/docs/deployment/fly-io`
- Repo: `BerriAI/litellm`
- Docker image: `ghcr.io/berriai/litellm:main-stable`
- Render deploy (one-click, similar pattern): `render.com/deploy?repo=https://github.com/BerriAI/litellm`

---

## Related Research

- LiteLLM self-hosting docs: `docs.litellm.ai/docs/simple_proxy`
- LiteLLM proxy architecture: `litellm/proxy/proxy_server.py` (FastAPI/uvicorn)
- Schema (PostgreSQL only): `litellm/proxy/schema.prisma`
- Example configs: `litellm/proxy/example_config_yaml/` (28 examples)
- Render deploy config (template for fly.toml): `render.yaml`

---

## Decision Points for Later

1. **Postgres**: Use Fly MPG ($38/mo) or external Neon/Supabase ($0-7/mo)?
2. **Redis**: Needed only at 2+ instances. Start without.
3. **Config approach**: env-only (simpler) vs. config.yaml (more control)
4. **Fork vs. upstream**: If using fork's Dockerfile, need to push custom image to GHCR or use `--local-only` deploy
5. **When to graduate**: At ~50+ users or when ops burden exceeds $40/mo, consider Portkey or Vercel AI Gateway
