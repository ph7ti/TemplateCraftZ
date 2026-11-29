"""Security hardening & Kerberos/SPNEGO trusted-proxy middleware."""

from __future__ import annotations

import os
import time
from collections import defaultdict, deque
from typing import Callable, Deque, Dict

from django.contrib.auth import get_user_model, login
from django.http import HttpRequest, HttpResponse, JsonResponse

from .auth_providers.registry import get_enabled_auth_providers, sync_user_roles_from_groups


class SecurityHeadersMiddleware:
    """Apply baseline HTTP hardening headers to every response."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        response.setdefault("X-Content-Type-Options", "nosniff")
        response.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        response.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none';",
        )
        return response


class TrustedProxyKerberosMiddleware:
    """Authenticate Kerberos/SPNEGO users terminated by a trusted reverse proxy (Nginx/Apache).

    NEVER trusts REMOTE_USER unless `REMOTE_ADDR` is explicitly listed in
    `AUTH_TRUSTED_PROXY_IPS` AND `AUTH_KERBEROS_ENABLED=true`.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        providers = get_enabled_auth_providers()
        if providers["kerberos"]["enabled"] and not getattr(request.user, "is_authenticated", False):
            trusted_ips = {
                ip.strip()
                for ip in os.environ.get("AUTH_TRUSTED_PROXY_IPS", "127.0.0.1,::1").split(",")
                if ip.strip()
            }
            remote_addr = request.META.get("REMOTE_ADDR", "")
            header_key = providers["kerberos"]["header"]
            raw_principal = (request.META.get(header_key) or "").strip()

            if remote_addr in trusted_ips and raw_principal:
                username = raw_principal.split("@", 1)[0].strip()
                if username:
                    User = get_user_model()
                    user, _ = User.objects.get_or_create(username=username)
                    sync_user_roles_from_groups(user, [os.environ.get("AUTH_DEFAULT_ROLE", "editor")])
                    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
                    request.session["auth_source"] = "kerberos"

        return self.get_response(request)


class SimpleRateLimitMiddleware:
    """In-memory sliding-window rate limiter for auth and Zabbix integration routes."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]):
        self.get_response = get_response
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)

    def __call__(self, request: HttpRequest) -> HttpResponse:
        limit = int(os.environ.get("RATE_LIMIT_SENSITIVE_PER_MIN", "60"))
        if limit > 0 and (request.path.startswith("/login") or "/zabbix/" in request.path):
            now = time.monotonic()
            key = f"{request.META.get('REMOTE_ADDR', 'local')}:{request.path}"
            bucket = self._hits[key]
            while bucket and (now - bucket[0]) > 60.0:
                bucket.popleft()
            if len(bucket) >= limit:
                return JsonResponse(
                    {"error": "Muitas requisições em pouco tempo. Tente novamente em instantes.", "code": "rate_limited"},
                    status=429,
                )
            bucket.append(now)
        return self.get_response(request)
