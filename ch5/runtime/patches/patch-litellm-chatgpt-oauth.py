#!/usr/bin/env python3
"""Patch LiteLLM ChatGPT OAuth handling in-place."""

from __future__ import annotations

from pathlib import Path

ROOT = Path("/app/.venv/lib/python3.13/site-packages/litellm")


def patch_authenticator() -> None:
    path = ROOT / "llms/chatgpt/authenticator.py"
    text = path.read_text()
    backup = path.with_suffix(path.suffix + ".bak-oauth-rr")
    if not backup.exists():
        backup.write_text(text)
    else:
        text = backup.read_text()

    replacements = [
        (
            """    def get_access_token(self) -> str:
        auth_data = self._read_auth_file()
        if auth_data:
            access_token = auth_data.get("access_token")
            if access_token and not self._is_token_expired(auth_data, access_token):
                return access_token
            refresh_token = auth_data.get("refresh_token")
            if refresh_token:
                try:
                    refreshed = self._refresh_tokens(refresh_token)
                    return refreshed["access_token"]
                except RefreshAccessTokenError as exc:
                    verbose_logger.warning(
                        "ChatGPT refresh token failed, re-login required: %s", exc
                    )

        cooldown_remaining = self._get_device_code_cooldown_remaining(auth_data)
        if cooldown_remaining > 0:
            token = self._wait_for_access_token(cooldown_remaining)
            if token:
                return token

        tokens = self._login_device_code()
        return tokens["access_token"]

    def get_account_id(self) -> Optional[str]:
        auth_data = self._read_auth_file()
        if not auth_data:
            return None
        account_id = auth_data.get("account_id")
        if account_id:
            return account_id
        id_token = auth_data.get("id_token")
        access_token = auth_data.get("access_token")
        derived = self._extract_account_id(id_token or access_token)
        if derived:
            auth_data["account_id"] = derived
            self._write_auth_file(auth_data)
        return derived
""",
            """    def _resolve_auth_file(self, auth_file: Optional[str] = None) -> str:
        if not auth_file:
            return self.auth_file
        if os.path.isabs(auth_file):
            return auth_file
        return os.path.join(self.token_dir, auth_file)

    def get_access_token(self, auth_file: Optional[str] = None) -> str:
        resolved_auth_file = self._resolve_auth_file(auth_file)
        auth_data = self._read_auth_file(resolved_auth_file)
        if auth_data:
            access_token = auth_data.get("access_token")
            if access_token and not self._is_token_expired(
                auth_data, access_token, resolved_auth_file
            ):
                return access_token
            refresh_token = auth_data.get("refresh_token")
            if refresh_token:
                try:
                    refreshed = self._refresh_tokens(refresh_token, resolved_auth_file)
                    return refreshed["access_token"]
                except RefreshAccessTokenError as exc:
                    verbose_logger.warning(
                        "ChatGPT refresh token failed, re-login required: %s", exc
                    )

        cooldown_remaining = self._get_device_code_cooldown_remaining(auth_data)
        if cooldown_remaining > 0:
            token = self._wait_for_access_token(
                cooldown_remaining, resolved_auth_file
            )
            if token:
                return token

        tokens = self._login_device_code(resolved_auth_file)
        return tokens["access_token"]

    def get_account_id(self, auth_file: Optional[str] = None) -> Optional[str]:
        resolved_auth_file = self._resolve_auth_file(auth_file)
        auth_data = self._read_auth_file(resolved_auth_file)
        if not auth_data:
            return None
        account_id = auth_data.get("account_id")
        if account_id:
            return account_id
        id_token = auth_data.get("id_token")
        access_token = auth_data.get("access_token")
        derived = self._extract_account_id(id_token or access_token)
        if derived:
            auth_data["account_id"] = derived
            self._write_auth_file(auth_data, resolved_auth_file)
        return derived
""",
        ),
        (
            """    def _read_auth_file(self) -> Optional[Dict[str, Any]]:
        try:
            with open(self.auth_file, "r") as f:
                return json.load(f)
        except IOError:
            return None
        except json.JSONDecodeError as exc:
            verbose_logger.warning("Invalid ChatGPT auth file: %s", exc)
            return None

    def _write_auth_file(self, data: Dict[str, Any]) -> None:
        try:
            with open(self.auth_file, "w") as f:
                json.dump(data, f)
        except IOError as exc:
            verbose_logger.error("Failed to write ChatGPT auth file: %s", exc)

    def _is_token_expired(self, auth_data: Dict[str, Any], access_token: str) -> bool:
        expires_at = auth_data.get("expires_at")
        if expires_at is None:
            expires_at = self._get_expires_at(access_token)
            if expires_at:
                auth_data["expires_at"] = expires_at
                self._write_auth_file(auth_data)
        if expires_at is None:
            return True
        return time.time() >= float(expires_at) - TOKEN_EXPIRY_SKEW_SECONDS
""",
            """    def _read_auth_file(self, auth_file: Optional[str] = None) -> Optional[Dict[str, Any]]:
        try:
            with open(auth_file or self.auth_file, "r") as f:
                return json.load(f)
        except IOError:
            return None
        except json.JSONDecodeError as exc:
            verbose_logger.warning("Invalid ChatGPT auth file: %s", exc)
            return None

    def _write_auth_file(
        self, data: Dict[str, Any], auth_file: Optional[str] = None
    ) -> None:
        try:
            with open(auth_file or self.auth_file, "w") as f:
                json.dump(data, f)
        except IOError as exc:
            verbose_logger.error("Failed to write ChatGPT auth file: %s", exc)

    def _is_token_expired(
        self,
        auth_data: Dict[str, Any],
        access_token: str,
        auth_file: Optional[str] = None,
    ) -> bool:
        expires_at = auth_data.get("expires_at")
        if expires_at is None:
            expires_at = self._get_expires_at(access_token)
            if expires_at:
                auth_data["expires_at"] = expires_at
                self._write_auth_file(auth_data, auth_file)
        if expires_at is None:
            return True
        return time.time() >= float(expires_at) - TOKEN_EXPIRY_SKEW_SECONDS
""",
        ),
        (
            "    def _login_device_code(self) -> Dict[str, str]:",
            "    def _login_device_code(self, auth_file: Optional[str] = None) -> Dict[str, str]:",
        ),
        ("            self._read_auth_file()\n        )", "            self._read_auth_file(auth_file)\n        )"),
        (
            "            token = self._wait_for_access_token(cooldown_remaining)",
            "            token = self._wait_for_access_token(cooldown_remaining, auth_file)",
        ),
        ("        self._record_device_code_request()", "        self._record_device_code_request(auth_file)"),
        (
            "        self._write_auth_file(auth_data)\n        return tokens",
            "        self._write_auth_file(auth_data, auth_file)\n        return tokens",
        ),
        (
            "    def _refresh_tokens(self, refresh_token: str) -> Dict[str, str]:",
            "    def _refresh_tokens(\n        self, refresh_token: str, auth_file: Optional[str] = None\n    ) -> Dict[str, str]:",
        ),
        (
            "        self._write_auth_file(auth_data)\n        return refreshed",
            "        self._write_auth_file(auth_data, auth_file)\n        return refreshed",
        ),
        (
            "    def _record_device_code_request(self) -> None:",
            "    def _record_device_code_request(self, auth_file: Optional[str] = None) -> None:",
        ),
        (
            "        auth_data = self._read_auth_file() or {}",
            "        auth_data = self._read_auth_file(auth_file) or {}",
        ),
        (
            "        self._write_auth_file(auth_data)\n\n    def _wait_for_access_token(self, timeout_seconds: float) -> Optional[str]:",
            "        self._write_auth_file(auth_data, auth_file)\n\n    def _wait_for_access_token(\n        self, timeout_seconds: float, auth_file: Optional[str] = None\n    ) -> Optional[str]:",
        ),
        (
            "            auth_data = self._read_auth_file()\n            if auth_data:",
            "            auth_data = self._read_auth_file(auth_file)\n            if auth_data:",
        ),
        (
            "                if access_token and not self._is_token_expired(auth_data, access_token):",
            "                if access_token and not self._is_token_expired(\n                    auth_data, access_token, auth_file\n                ):",
        ),
    ]
    for old, new in replacements:
        if old in text:
            text = text.replace(old, new)

    path.write_text(text)


def patch_responses_transform() -> None:
    path = ROOT / "llms/chatgpt/responses/transformation.py"
    text = path.read_text()
    backup = path.with_suffix(path.suffix + ".bak-output-items")
    if not backup.exists():
        backup.write_text(text)

    text = text.replace(
        "from typing import Any, Optional",
        "from typing import Any, Dict, List, Optional",
    )
    text = text.replace(
        "    ensure_chatgpt_session_id,\n    get_chatgpt_default_headers,",
        "    ensure_chatgpt_session_id,\n    get_chatgpt_auth_file,\n    get_chatgpt_default_headers,",
    )

    old = """    ) -> dict:
        try:
            access_token = self.authenticator.get_access_token()
        except GetAccessTokenError as e:
            raise AuthenticationError(
                model=model,
                llm_provider=\"chatgpt\",
                message=str(e),
            )

        account_id = self.authenticator.get_account_id()
        session_id = ensure_chatgpt_session_id(litellm_params)
"""
    new = """    ) -> dict:
        auth_file = get_chatgpt_auth_file(litellm_params)
        try:
            access_token = self.authenticator.get_access_token(auth_file=auth_file)
        except GetAccessTokenError as e:
            raise AuthenticationError(
                model=model,
                llm_provider=\"chatgpt\",
                message=str(e),
            )

        account_id = self.authenticator.get_account_id(auth_file=auth_file)
        session_id = ensure_chatgpt_session_id(litellm_params)
"""
    if old in text:
        text = text.replace(old, new)

    old = """        completed_response = None
        error_message = None
        for chunk in body_text.splitlines():
"""
    new = """        completed_response = None
        error_message = None
        output_items_by_index: Dict[int, Any] = {}
        output_text_by_index: Dict[int, str] = {}
        for chunk in body_text.splitlines():
"""
    if old in text:
        text = text.replace(old, new)

    path.write_text(text)


def main() -> None:
    patch_authenticator()
    patch_responses_transform()


if __name__ == "__main__":
    main()
