"""OIDC / Keycloak authentication provider (Authorization Code + PKCE S256).

Uses Python standard library (`urllib.request`, `hashlib`, `secrets`) so zero extra
dependencies are needed for Keycloak OIDC federation (which can also broker AD/LDAP,
Kerberos and SAML centrally).
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, Optional, Tuple


class OidcError(RuntimeError):
    """Raised on OIDC discovery, token exchange or state mismatch errors."""


def generate_pkce_pair() -> Tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def _default_http_json(url: str, *, data: Optional[bytes] = None, headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    req = urllib.request.Request(url, data=data, headers=headers or {}, method="POST" if data is not None else "GET")
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_oidc_settings() -> Dict[str, str]:
    return {
        "issuer_url": os.environ.get("AUTH_OIDC_ISSUER_URL", "").rstrip("/"),
        "client_id": os.environ.get("AUTH_OIDC_CLIENT_ID", "").strip(),
        "client_secret": os.environ.get("AUTH_OIDC_CLIENT_SECRET", "").strip(),
        "scopes": os.environ.get("AUTH_OIDC_SCOPES", "openid profile email").strip(),
        "redirect_uri": os.environ.get("AUTH_OIDC_REDIRECT_URI", "").strip(),
    }


def discover_oidc_config(
    issuer_url: str,
    *,
    http_json: Callable[..., Dict[str, Any]] = _default_http_json,
) -> Dict[str, Any]:
    if not issuer_url:
        raise OidcError("AUTH_OIDC_ISSUER_URL não configurado")
    url = f"{issuer_url.rstrip('/')}/.well-known/openid-configuration"
    try:
        doc = http_json(url)
    except Exception as exc:
        raise OidcError(f"Falha ao obter discovery OIDC em {url}: {exc}") from exc
    if "authorization_endpoint" not in doc or "token_endpoint" not in doc:
        raise OidcError("Documento OIDC discovery incompleto")
    return doc


def build_authorization_url(
    discovery: Dict[str, Any],
    *,
    client_id: str,
    redirect_uri: str,
    state: str,
    code_challenge: str,
    scopes: str = "openid profile email",
) -> str:
    params = urllib.parse.urlencode(
        {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": scopes,
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
    )
    return f"{discovery['authorization_endpoint']}?{params}"


def exchange_code_for_userinfo(
    discovery: Dict[str, Any],
    *,
    code: str,
    client_id: str,
    client_secret: str,
    redirect_uri: str,
    code_verifier: str,
    http_json: Callable[..., Dict[str, Any]] = _default_http_json,
) -> Dict[str, Any]:
    form_data = urllib.parse.urlencode(
        {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
            "client_id": client_id,
            "client_secret": client_secret,
            "code_verifier": code_verifier,
        }
    ).encode("utf-8")

    try:
        token_resp = http_json(
            discovery["token_endpoint"],
            data=form_data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
    except Exception as exc:
        raise OidcError(f"Falha na troca do authorization code OIDC: {exc}") from exc

    access_token = token_resp.get("access_token")
    if not access_token:
        raise OidcError("Provider OIDC não retornou access_token")

    userinfo_url = discovery.get("userinfo_endpoint")
    if not userinfo_url:
        raise OidcError("Provider OIDC não expõe userinfo_endpoint")

    try:
        claims = http_json(userinfo_url, headers={"Authorization": f"Bearer {access_token}"})
    except Exception as exc:
        raise OidcError(f"Falha ao consultar userinfo OIDC: {exc}") from exc

    groups = list(claims.get("groups") or [])
    realm_access = claims.get("realm_access")
    if isinstance(realm_access, dict) and isinstance(realm_access.get("roles"), list):
        groups.extend(realm_access["roles"])

    username = str(claims.get("preferred_username") or claims.get("email") or claims.get("sub") or "").strip()
    if not username:
        raise OidcError("Claims OIDC não contêm identificador de usuário")

    return {
        "username": username,
        "email": str(claims.get("email") or ""),
        "first_name": str(claims.get("given_name") or ""),
        "last_name": str(claims.get("family_name") or ""),
        "groups": groups,
    }
