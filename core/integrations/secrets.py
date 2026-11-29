"""Secret resolution helper — tokens are NEVER stored in plaintext in DB or template JSON."""

from __future__ import annotations

import os


def resolve_zabbix_token(*, secret_env_var: str = "", session_token: str = "") -> str:
    """Resolve an API token from a request-scoped session value or an environment variable."""
    direct = str(session_token or "").strip()
    if direct:
        return direct
    env_name = str(secret_env_var or "").strip()
    if env_name:
        return os.environ.get(env_name, "").strip()
    return ""


def has_env_secret(secret_env_var: str) -> bool:
    env_name = str(secret_env_var or "").strip()
    return bool(env_name and os.environ.get(env_name, "").strip())
