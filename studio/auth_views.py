"""Authentication views: Local/LDAP login, OIDC (Keycloak) login/callback, SAML metadata/login/ACS, /auth/me."""

from __future__ import annotations

import secrets
from typing import Any

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.csrf import csrf_exempt, ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from core.context import AuditEvent
from .auth_context import build_request_context
from .auth_providers.oidc import (
    OidcError,
    build_authorization_url,
    discover_oidc_config,
    exchange_code_for_userinfo,
    generate_pkce_pair,
    get_oidc_settings,
)
from .auth_providers.registry import get_enabled_auth_providers, sync_user_roles_from_groups
from .auth_providers.saml import SamlError, build_authn_request_redirect_url, build_sp_metadata_xml
from .repository import DjangoAuditLogger

_audit = DjangoAuditLogger()


def _base_url(request: HttpRequest) -> str:
    return f"{request.scheme}://{request.get_host()}"


@require_GET
def auth_me(request: HttpRequest) -> JsonResponse:
    ctx = build_request_context(request)
    auth_mode = getattr(settings, "TEMPLATECRAFTZ_AUTH_MODE", "dev_anonymous")
    is_auth = bool(getattr(request.user, "is_authenticated", False))
    return JsonResponse(
        {
            "auth_mode": auth_mode,
            "authenticated": is_auth or auth_mode == "dev_anonymous",
            "user": {
                "username": ctx.actor.username,
                "email": ctx.actor.email,
                "roles": list(ctx.actor.roles),
                "auth_source": ctx.actor.auth_source,
            },
            "providers": get_enabled_auth_providers(),
        }
    )


@ensure_csrf_cookie
@require_http_methods(["GET", "POST"])
def login_view(request: HttpRequest) -> HttpResponse:
    providers = get_enabled_auth_providers()
    error = ""
    next_url = request.GET.get("next") or request.POST.get("next") or "/"
    if not next_url.startswith("/"):
        next_url = "/"

    if request.method == "POST":
        username = (request.POST.get("username") or "").strip()
        password = request.POST.get("password") or ""
        user = authenticate(request, username=username, password=password)
        if user is not None and user.is_active:
            login(request, user)
            backend_name = getattr(user, "backend", "")
            source = "ldap" if "ldap" in backend_name.lower() else "local"
            request.session["auth_source"] = source
            _audit.record(
                AuditEvent(
                    action="auth.login",
                    target_type="user",
                    target_id=str(user.pk),
                    actor_username=user.get_username(),
                    actor_source=source,
                    request_id=request.headers.get("X-Request-Id", ""),
                )
            )
            return redirect(next_url)
        error = "Usuário ou senha inválidos."

    return render(
        request,
        "login.html",
        {
            "error": error,
            "next_url": next_url,
            "providers": providers,
            "auth_mode": getattr(settings, "TEMPLATECRAFTZ_AUTH_MODE", "dev_anonymous"),
        },
    )


@require_POST
def logout_view(request: HttpRequest) -> HttpResponse:
    if getattr(request.user, "is_authenticated", False):
        _audit.record(
            AuditEvent(
                action="auth.logout",
                target_type="user",
                target_id=str(request.user.pk),
                actor_username=request.user.get_username(),
                actor_source=request.session.get("auth_source", "local"),
                request_id=request.headers.get("X-Request-Id", ""),
            )
        )
    logout(request)
    if request.headers.get("Accept", "").startswith("application/json"):
        return JsonResponse({"ok": True})
    return redirect("/login/")


@require_GET
def oidc_login(request: HttpRequest) -> HttpResponse:
    providers = get_enabled_auth_providers()
    if not providers["oidc"]["enabled"]:
        return JsonResponse({"error": "Autenticação OIDC/Keycloak não está habilitada"}, status=400)

    cfg = get_oidc_settings()
    redirect_uri = cfg["redirect_uri"] or f"{_base_url(request)}/auth/oidc/callback"
    state = secrets.token_urlsafe(24)
    verifier, challenge = generate_pkce_pair()
    request.session["oidc_state"] = state
    request.session["oidc_verifier"] = verifier
    request.session["oidc_redirect_uri"] = redirect_uri

    try:
        discovery = discover_oidc_config(cfg["issuer_url"])
        url = build_authorization_url(
            discovery,
            client_id=cfg["client_id"],
            redirect_uri=redirect_uri,
            state=state,
            code_challenge=challenge,
            scopes=cfg["scopes"],
        )
        return redirect(url)
    except OidcError as exc:
        return JsonResponse({"error": str(exc), "code": "oidc_error"}, status=502)


@require_GET
def oidc_callback(request: HttpRequest) -> HttpResponse:
    expected_state = request.session.pop("oidc_state", "")
    verifier = request.session.pop("oidc_verifier", "")
    redirect_uri = request.session.pop("oidc_redirect_uri", f"{_base_url(request)}/auth/oidc/callback")

    if not expected_state or request.GET.get("state") != expected_state:
        return JsonResponse({"error": "Estado OIDC inválido (possível CSRF)"}, status=400)
    code = (request.GET.get("code") or "").strip()
    if not code:
        return JsonResponse({"error": "Código OIDC ausente no callback"}, status=400)

    cfg = get_oidc_settings()
    try:
        discovery = discover_oidc_config(cfg["issuer_url"])
        info = exchange_code_for_userinfo(
            discovery,
            code=code,
            client_id=cfg["client_id"],
            client_secret=cfg["client_secret"],
            redirect_uri=redirect_uri,
            code_verifier=verifier,
        )
    except OidcError as exc:
        return JsonResponse({"error": str(exc), "code": "oidc_error"}, status=502)

    User = get_user_model()
    user, _ = User.objects.get_or_create(
        username=info["username"],
        defaults={"email": info["email"], "first_name": info["first_name"], "last_name": info["last_name"]},
    )
    sync_user_roles_from_groups(user, info["groups"])
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    request.session["auth_source"] = "oidc"
    _audit.record(
        AuditEvent(
            action="auth.login.oidc",
            target_type="user",
            target_id=str(user.pk),
            actor_username=user.get_username(),
            actor_source="oidc",
            request_id=request.headers.get("X-Request-Id", ""),
            metadata={"groups": info["groups"]},
        )
    )
    return redirect("/")


@require_GET
def saml_metadata(request: HttpRequest) -> HttpResponse:
    xml = build_sp_metadata_xml(_base_url(request))
    return HttpResponse(xml, content_type="application/samlmetadata+xml; charset=utf-8")


@require_GET
def saml_login(request: HttpRequest) -> HttpResponse:
    if not get_enabled_auth_providers()["saml"]["enabled"]:
        return JsonResponse({"error": "Autenticação SAML 2.0 não está habilitada"}, status=400)
    try:
        url = build_authn_request_redirect_url(_base_url(request), relay_state=request.GET.get("next") or "/")
        return redirect(url)
    except SamlError as exc:
        return JsonResponse({"error": str(exc), "code": "saml_error"}, status=400)


@csrf_exempt
@require_POST
def saml_acs(request: HttpRequest) -> HttpResponse:
    """Assertion Consumer Service — requires `python3-saml` for cryptographic XML signature validation."""
    if not get_enabled_auth_providers()["saml"]["enabled"]:
        return JsonResponse({"error": "SAML 2.0 não está habilitado"}, status=400)
    try:
        import onelogin.saml2.auth  # type: ignore  # pragma: no cover
    except ImportError:
        return JsonResponse(
            {
                "error": "Para validar asserções SAML diretamente, instale `requirements-enterprise.txt` (python3-saml) ou federe SAML pelo Keycloak OIDC Broker.",
                "code": "saml_library_required",
            },
            status=501,
        )
    return JsonResponse({"error": "Configure o certificado X.509 do IdP em AUTH_SAML_IDP_CERT"}, status=400)
