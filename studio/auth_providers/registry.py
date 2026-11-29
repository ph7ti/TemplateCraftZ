"""Central registry of enabled auth providers + RBAC group synchronization."""

from __future__ import annotations

import os
from typing import Any, Dict, Iterable

from django.contrib.auth.models import Group

RBAC_ROLES = ("viewer", "editor", "publisher", "admin")


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def get_enabled_auth_providers() -> Dict[str, Any]:
    """Return status & safe public config of all 4 enterprise auth mechanisms."""
    oidc_enabled = _env_bool("AUTH_OIDC_ENABLED", False) and bool(
        os.environ.get("AUTH_OIDC_ISSUER_URL") and os.environ.get("AUTH_OIDC_CLIENT_ID")
    )
    ldap_enabled = _env_bool("AUTH_LDAP_ENABLED", False) and bool(os.environ.get("AUTH_LDAP_SERVER_URI"))
    kerberos_enabled = _env_bool("AUTH_KERBEROS_ENABLED", False)
    saml_enabled = _env_bool("AUTH_SAML_ENABLED", False) and bool(os.environ.get("AUTH_SAML_IDP_SSO_URL"))
    local_enabled = _env_bool("AUTH_LOCAL_ENABLED", True)

    return {
        "local": {"enabled": local_enabled, "label": "Usuário Local"},
        "ldap": {"enabled": ldap_enabled, "label": "LDAP / Active Directory"},
        "kerberos": {
            "enabled": kerberos_enabled,
            "label": "Kerberos (SPNEGO)",
            "header": os.environ.get("AUTH_TRUSTED_PROXY_HEADER", "HTTP_REMOTE_USER"),
        },
        "oidc": {
            "enabled": oidc_enabled,
            "label": os.environ.get("AUTH_OIDC_DISPLAY_NAME", "Keycloak (OIDC)"),
            "login_url": "/auth/oidc/login" if oidc_enabled else "",
        },
        "saml": {
            "enabled": saml_enabled,
            "label": os.environ.get("AUTH_SAML_DISPLAY_NAME", "SSO Corporativo (SAML 2.0)"),
            "login_url": "/auth/saml/login" if saml_enabled else "",
            "metadata_url": "/auth/saml/metadata" if saml_enabled else "",
        },
    }


def sync_user_roles_from_groups(user: Any, external_groups: Iterable[str]) -> None:
    """Map external OIDC/LDAP/SAML group names to canonical TemplateCraftZ RBAC Django Groups."""
    normalized = {str(g).strip().lower().lstrip("/") for g in (external_groups or []) if str(g).strip()}

    role_env_map = {
        "admin": os.environ.get("AUTH_ROLE_ADMIN_GROUPS", "admin,tcz-admin,zabbix-admins"),
        "publisher": os.environ.get("AUTH_ROLE_PUBLISHER_GROUPS", "publisher,tcz-publisher,zabbix-publishers"),
        "editor": os.environ.get("AUTH_ROLE_EDITOR_GROUPS", "editor,tcz-editor,monitoring-team"),
        "viewer": os.environ.get("AUTH_ROLE_VIEWER_GROUPS", "viewer,tcz-viewer"),
    }

    matched_roles = set()
    for role, csv_names in role_env_map.items():
        allowed = {n.strip().lower() for n in csv_names.split(",") if n.strip()}
        if normalized & allowed:
            matched_roles.add(role)

    if not matched_roles:
        matched_roles.add(os.environ.get("AUTH_DEFAULT_ROLE", "viewer").strip().lower())

    for role in RBAC_ROLES:
        grp, _ = Group.objects.get_or_create(name=role)
        if role in matched_roles:
            user.groups.add(grp)
        else:
            user.groups.remove(grp)
