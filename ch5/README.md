# CH5 LiteLLM Runtime

This folder is the CH5-owned runtime layer for LiteLLM.

- Upstream source lives in this rig root.
- CH5 runtime files live in `ch5/runtime/`.
- Mac mini bootstrap and deploy helpers live in `ch5/scripts/`.
- Generated proxy config source of truth remains `~/.config/opencode/litellm-proxy.yaml`.

Current migration target:

- Old host: Dell LXC `201`
- New host: `macmini.lan`
- New runtime dir: `~/gt/litellm-runtime`

Core commands:

```bash
ch5/scripts/bootstrap-macmini.sh
ch5/scripts/deploy-macmini.sh
python3 ch5/scripts/check-health.py --host http://macmini.lan:4000
```
