#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
LOCAL_SECRET_FILE = ROOT / ".hush.local"
GLOBAL_HUSH_KEY_FILE = Path.home() / ".config/sops/age/keys/hush-global.txt"
GLOBAL_HUSH_CONFIG = Path.home() / ".hush/.sops.yaml"
GLOBAL_HUSH_RUNTIME = Path.home() / ".hush/.hush/files/env/targets/root/runtime.encrypted"
CF_PROJECT_HELPER = Path.home() / ".config/skillshare/skills/cloudflare-project-ops/scripts/cf-project.sh"

ACCOUNT_ID = os.environ.get("CF_ACCOUNT_ID", "25bb5f8d9ec4a36106f0ff6b519133b1")
ZONE_NAME = "ch5.me"
HOSTNAME = "litellm.ch5.me"
PUBLIC_URL = f"https://{HOSTNAME}"
TUNNEL_NAME = "litellm-proxy"
ACCESS_APP_NAME = "litellm access"
ACCESS_TEAM_NAME = os.environ.get("CF_ACCESS_TEAM_NAME", "chriscode")
ACCESS_EMAIL = os.environ.get("LITELLM_ACCESS_EMAIL", "hassoncs@gmail.com")
SERVICE_AUTH_TOKEN_NAME = "litellm-ch5-agent"
TUNNEL_SECRET_KEY = "LITELLM_CLOUDFLARE_TUNNEL_TOKEN"
ACCESS_CLIENT_ID_KEY = "LITELLM_CF_ACCESS_CLIENT_ID"
ACCESS_CLIENT_SECRET_KEY = "LITELLM_CF_ACCESS_CLIENT_SECRET"
ACCESS_AUD_KEY = "LITELLM_CF_ACCESS_AUD"
PUBLIC_URL_KEY = "LITELLM_PUBLIC_URL"


def global_hush_runtime_value(key: str) -> str:
    if not GLOBAL_HUSH_KEY_FILE.exists() or not GLOBAL_HUSH_RUNTIME.exists():
        return ""

    cmd = [
        "sops",
        "--input-type",
        "yaml",
        "--output-type",
        "json",
        "-d",
        str(GLOBAL_HUSH_RUNTIME),
    ]
    env = {
        **os.environ,
        "SOPS_AGE_KEY_FILE": str(GLOBAL_HUSH_KEY_FILE),
        "SOPS_CONFIG": str(GLOBAL_HUSH_CONFIG),
    }
    result = subprocess.run(cmd, capture_output=True, text=True, env=env, check=False)
    if result.returncode != 0:
        return ""

    data = json.loads(result.stdout)
    return data.get("entries", {}).get(f"env/targets/root/runtime/{key}", {}).get("value", "")


def get_first_available_token(*keys: str) -> str:
    for key in keys:
        value = os.environ.get(key, "") or global_hush_runtime_value(key)
        if value:
            return value
    return ""


def get_cf_api_token() -> str:
    token = get_first_available_token(
        "CLOUDFLARE_MASTER_API_TOKEN",
        "CLOUD_FLARE_MASTER_API_TOKEN",
        "CLOUDFLARE_TUNNEL_API_TOKEN",
        "CLOUDFLARE_API_TOKEN",
    )
    if token:
        return token

    subprocess.run(
        [str(CF_PROJECT_HELPER), "whoami"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        env={
            **os.environ,
            "CLOUDFLARE_API_TOKEN": "",
            "CLOUDFLARE_DNS_API_TOKEN": "",
        },
    )
    token = get_first_available_token(
        "CLOUDFLARE_MASTER_API_TOKEN",
        "CLOUD_FLARE_MASTER_API_TOKEN",
        "CLOUDFLARE_TUNNEL_API_TOKEN",
        "CLOUDFLARE_API_TOKEN",
    )
    if not token:
        raise SystemExit("Cloudflare API token is unavailable")
    return token


def get_cf_dns_token() -> str:
    token = get_first_available_token(
        "CLOUDFLARE_DNS_API_TOKEN",
        "CLOUDFLARE_MASTER_API_TOKEN",
        "CLOUD_FLARE_MASTER_API_TOKEN",
        "CLOUDFLARE_API_TOKEN",
    )
    if not token:
        raise SystemExit("Cloudflare DNS token is unavailable")
    return token


def cf_request_with_token(
    method: str,
    path: str,
    token: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    url = f"https://api.cloudflare.com/client/v4{path}"
    body = None
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    if payload is not None:
        body = json.dumps(payload).encode()

    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode()
        raise SystemExit(f"Cloudflare API {method} {path} failed: {exc.code} {detail}") from exc

    if not data.get("success"):
        raise SystemExit(f"Cloudflare API {method} {path} failed: {json.dumps(data)}")
    return data


def cf_request(method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    return cf_request_with_token(method, path, get_cf_api_token(), payload)


def cf_dns_request(method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    return cf_request_with_token(method, path, get_cf_dns_token(), payload)


def zone_id() -> str:
    query = urllib.parse.urlencode({"name": ZONE_NAME})
    results = cf_dns_request("GET", f"/zones?{query}").get("result", [])
    if not results:
        raise SystemExit(f"Unable to resolve Cloudflare zone {ZONE_NAME}")
    return str(results[0]["id"])


def list_tunnels() -> list[dict[str, Any]]:
    query = urllib.parse.urlencode({"is_deleted": "false", "name": TUNNEL_NAME})
    return cf_request("GET", f"/accounts/{ACCOUNT_ID}/cfd_tunnel?{query}").get("result", [])


def get_or_create_tunnel() -> dict[str, Any]:
    tunnels = list_tunnels()
    if tunnels:
        return tunnels[0]
    return cf_request(
        "POST",
        f"/accounts/{ACCOUNT_ID}/cfd_tunnel",
        {"name": TUNNEL_NAME, "config_src": "cloudflare"},
    )["result"]


def get_tunnel_token(tunnel_id: str) -> str:
    result = cf_request("GET", f"/accounts/{ACCOUNT_ID}/cfd_tunnel/{tunnel_id}/token").get("result", {})
    if isinstance(result, dict):
        return result.get("token", "")
    if isinstance(result, str):
        return result
    return ""


def find_access_app() -> dict[str, Any] | None:
    apps = cf_request("GET", f"/accounts/{ACCOUNT_ID}/access/apps").get("result", [])
    for app in apps:
        if app.get("domain") == HOSTNAME:
            return app
    return None


def create_access_app() -> dict[str, Any]:
    payload = {
        "name": ACCESS_APP_NAME,
        "domain": HOSTNAME,
        "type": "self_hosted",
        "session_duration": "24h",
        "app_launcher_visible": False,
    }
    return cf_request("POST", f"/accounts/{ACCOUNT_ID}/access/apps", payload)["result"]


def get_or_create_access_app() -> dict[str, Any]:
    app = find_access_app()
    if app is not None:
        return app
    return create_access_app()


def list_access_policies(app_id: str) -> list[dict[str, Any]]:
    return cf_request("GET", f"/accounts/{ACCOUNT_ID}/access/apps/{app_id}/policies").get("result", [])


def ensure_email_policy(app_id: str) -> None:
    name = "allow-chris"
    for policy in list_access_policies(app_id):
        if policy.get("name") == name:
            return
    payload = {
        "name": name,
        "precedence": 1,
        "decision": "allow",
        "include": [{"email": {"email": ACCESS_EMAIL}}],
        "require": [],
        "exclude": [],
    }
    cf_request("POST", f"/accounts/{ACCOUNT_ID}/access/apps/{app_id}/policies", payload)


def list_service_tokens() -> list[dict[str, Any]]:
    return cf_request("GET", f"/accounts/{ACCOUNT_ID}/access/service_tokens").get("result", [])


def get_or_create_service_token() -> dict[str, str]:
    for token in list_service_tokens():
        if token.get("name") == SERVICE_AUTH_TOKEN_NAME:
            client_id = current_local_secret(ACCESS_CLIENT_ID_KEY)
            client_secret = current_local_secret(ACCESS_CLIENT_SECRET_KEY)
            if client_id and client_secret:
                return {
                    "id": str(token["id"]),
                    "client_id": client_id,
                    "client_secret": client_secret,
                }
            raise SystemExit(
                f"Service token {SERVICE_AUTH_TOKEN_NAME} already exists in Cloudflare but local credentials are missing. Delete/recreate it intentionally or restore the local secret copy."
            )

    result = cf_request(
        "POST",
        f"/accounts/{ACCOUNT_ID}/access/service_tokens",
        {"name": SERVICE_AUTH_TOKEN_NAME, "duration": "8760h"},
    )["result"]
    return {
        "id": str(result["id"]),
        "client_id": str(result["client_id"]),
        "client_secret": str(result["client_secret"]),
    }


def ensure_service_policy(app_id: str, token_id: str) -> None:
    name = "allow-litellm-service-token"
    for policy in list_access_policies(app_id):
        if policy.get("name") == name:
            return
    payload = {
        "name": name,
        "precedence": 2,
        "decision": "non_identity",
        "include": [{"service_token": {"token_id": token_id}}],
        "require": [],
        "exclude": [],
    }
    cf_request("POST", f"/accounts/{ACCOUNT_ID}/access/apps/{app_id}/policies", payload)


def configure_tunnel(tunnel_id: str) -> None:
    payload = {
        "config": {
            "ingress": [
                {
                    "hostname": HOSTNAME,
                    "service": "http://127.0.0.1:4000",
                },
                {"service": "http_status:404"},
            ]
        }
    }
    cf_request(
        "PUT",
        f"/accounts/{ACCOUNT_ID}/cfd_tunnel/{tunnel_id}/configurations",
        payload,
    )


def upsert_dns(tunnel_id: str) -> None:
    zone = zone_id()
    query = urllib.parse.urlencode({"type": "CNAME", "name": HOSTNAME})
    existing = cf_dns_request("GET", f"/zones/{zone}/dns_records?{query}").get("result", [])
    payload = {
        "type": "CNAME",
        "name": HOSTNAME,
        "content": f"{tunnel_id}.cfargotunnel.com",
        "proxied": True,
    }
    if existing:
        cf_dns_request("PUT", f"/zones/{zone}/dns_records/{existing[0]['id']}", payload)
    else:
        cf_dns_request("POST", f"/zones/{zone}/dns_records", payload)


def tunnel_status(tunnel_id: str) -> dict[str, Any]:
    return cf_request("GET", f"/accounts/{ACCOUNT_ID}/cfd_tunnel/{tunnel_id}")["result"]


def current_local_secret(key: str) -> str:
    if not LOCAL_SECRET_FILE.exists():
        return ""
    for line in LOCAL_SECRET_FILE.read_text().splitlines():
        if not line or line.lstrip().startswith("#") or "=" not in line:
            continue
        cur_key, cur_value = line.split("=", 1)
        if cur_key == key:
            return cur_value
    return ""


def update_local_secrets(updates: dict[str, str]) -> None:
    lines = LOCAL_SECRET_FILE.read_text().splitlines() if LOCAL_SECRET_FILE.exists() else []
    order: list[str] = []
    env: dict[str, str] = {}
    for line in lines:
        if not line or line.lstrip().startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        order.append(key)
        env[key] = value

    for key, value in updates.items():
        if key not in env:
            order.append(key)
        env[key] = value

    rendered = "\n".join(f"{key}={env[key]}" for key in order) + "\n"
    with tempfile.NamedTemporaryFile("w", delete=False) as handle:
        handle.write(rendered)
        tmp_path = Path(handle.name)
    tmp_path.chmod(0o600)
    LOCAL_SECRET_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp_path.replace(LOCAL_SECRET_FILE)
    LOCAL_SECRET_FILE.chmod(0o600)


def ensure_resources() -> dict[str, Any]:
    tunnel = get_or_create_tunnel()
    app = get_or_create_access_app()
    token = get_or_create_service_token()

    aud = app.get("aud")
    if not aud:
        raise SystemExit(f"Cloudflare Access app for {HOSTNAME} did not return an aud tag")

    ensure_email_policy(str(app["id"]))
    ensure_service_policy(str(app["id"]), token["id"])

    tunnel_id = str(tunnel["id"])
    configure_tunnel(tunnel_id)
    upsert_dns(tunnel_id)

    tunnel_run_token = get_tunnel_token(tunnel_id)
    if not tunnel_run_token:
        raise SystemExit("Cloudflare tunnel token lookup returned an empty value")

    update_local_secrets(
        {
            TUNNEL_SECRET_KEY: tunnel_run_token,
            ACCESS_CLIENT_ID_KEY: token["client_id"],
            ACCESS_CLIENT_SECRET_KEY: token["client_secret"],
            ACCESS_AUD_KEY: str(aud),
            PUBLIC_URL_KEY: PUBLIC_URL,
        }
    )

    return {
        "hostname": HOSTNAME,
        "public_url": PUBLIC_URL,
        "tunnel_id": tunnel_id,
        "access_app_id": str(app["id"]),
        "access_aud": str(aud),
        "service_token_id": token["id"],
        "service_token_name": SERVICE_AUTH_TOKEN_NAME,
    }


def run_root_script(*args: str) -> None:
    subprocess.run(["bash", str(ROOT / "scripts/mac-mini-runtime.sh"), *args], cwd=ROOT, check=True)


def apply_remote() -> None:
    run_root_script("push-env")
    run_root_script("restart")


def show_status() -> None:
    app = find_access_app()
    tunnel = next(iter(list_tunnels()), None)
    zone = zone_id()
    dns_query = urllib.parse.urlencode({"type": "CNAME", "name": HOSTNAME})
    dns_records = cf_dns_request("GET", f"/zones/{zone}/dns_records?{dns_query}").get("result", [])
    payload: dict[str, Any] = {
        "hostname": HOSTNAME,
        "public_url": PUBLIC_URL,
        "dns_records": dns_records,
        "access_app": {
            "exists": bool(app),
            "id": app.get("id") if app else None,
            "aud": app.get("aud") if app else None,
            "domain": app.get("domain") if app else None,
        },
        "local_secret_file": str(LOCAL_SECRET_FILE),
        "local_has_tunnel_token": bool(current_local_secret(TUNNEL_SECRET_KEY)),
        "local_has_access_client_id": bool(current_local_secret(ACCESS_CLIENT_ID_KEY)),
        "local_has_access_client_secret": bool(current_local_secret(ACCESS_CLIENT_SECRET_KEY)),
    }
    if tunnel is not None:
        payload["tunnel"] = tunnel_status(str(tunnel["id"]))
    print(json.dumps(payload, indent=2, sort_keys=True))


def reconcile() -> None:
    result = ensure_resources()
    apply_remote()
    for _ in range(10):
        tunnel = tunnel_status(result["tunnel_id"])
        if tunnel.get("status") in {"healthy", "degraded"} and tunnel.get("connections"):
            break
        time.sleep(3)
    print(json.dumps(result, indent=2, sort_keys=True))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Provision the LiteLLM Cloudflare tunnel, Access app, and Mac mini runtime wiring"
    )
    parser.add_argument("command", choices=["status", "ensure", "apply-remote", "reconcile"])
    args = parser.parse_args()

    if args.command == "status":
        show_status()
    elif args.command == "ensure":
        print(json.dumps(ensure_resources(), indent=2, sort_keys=True))
    elif args.command == "apply-remote":
        apply_remote()
    else:
        reconcile()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
