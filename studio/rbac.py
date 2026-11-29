"""RBAC enforcement decorators for Django views and REST API endpoints."""

from __future__ import annotations

from functools import wraps
from typing import Callable

from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect

from core.context import AuditEvent
from .auth_context import build_request_context
from .repository import DjangoAuditLogger

_audit = DjangoAuditLogger()


def is_auth_enforced() -> bool:
    return getattr(settings, "TEMPLATECRAFTZ_AUTH_MODE", "dev_anonymous") == "enforced"


def require_role(role: str, *, api: bool = True) -> Callable:
    """Enforce authentication & RBAC role when `TEMPLATECRAFTZ_AUTH_MODE == 'enforced'`.

    In `dev_anonymous` mode (local lab), requests pass through as `local-dev (admin)`.
    """

    def decorator(view_func: Callable) -> Callable:
        @wraps(view_func)
        def _wrapped(request: HttpRequest, *args, **kwargs) -> HttpResponse:
            if not is_auth_enforced():
                return view_func(request, *args, **kwargs)

            user = getattr(request, "user", None)
            if user is None or not getattr(user, "is_authenticated", False):
                if api:
                    return JsonResponse(
                        {"error": "Autenticação necessária. Faça login primeiro.", "code": "unauthenticated"},
                        status=401,
                    )
                return redirect(f"/login/?next={request.get_full_path()}")

            ctx = build_request_context(request)
            if not ctx.actor.has_role(role):
                _audit.record(
                    AuditEvent(
                        action="auth.role_denied",
                        target_type="endpoint",
                        target_id=request.path,
                        actor_username=ctx.actor.username,
                        actor_source=ctx.actor.auth_source,
                        request_id=ctx.request_id,
                        metadata={"required_role": role, "actor_roles": list(ctx.actor.roles)},
                    )
                )
                return JsonResponse(
                    {
                        "error": f"Permissão insuficiente. Papel exigido: '{role}'.",
                        "code": "forbidden_role",
                        "required_role": role,
                    },
                    status=403,
                )

            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator
