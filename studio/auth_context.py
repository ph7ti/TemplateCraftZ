"""Translate a Django HttpRequest into a framework-agnostic core RequestContext.

In Stage 1 (dev_anonymous), unauthenticated requests resolve to a local-dev Principal.
In Stage 5 (enforced), Django auth backends (Local, OIDC/Keycloak, LDAP, SAML) populate
`request.user` and map groups to RBAC roles (`viewer`, `editor`, `publisher`, `admin`).
"""

from __future__ import annotations

import uuid

from django.http import HttpRequest

from core.context import Principal, RequestContext


def build_request_context(request: HttpRequest) -> RequestContext:
    user = getattr(request, "user", None)
    request_id = request.headers.get("X-Request-Id") or uuid.uuid4().hex[:16]
    source_ip = request.META.get("REMOTE_ADDR", "")

    if user is not None and getattr(user, "is_authenticated", False):
        groups = tuple(user.groups.values_list("name", flat=True))
        roles = ["viewer"]
        if user.is_superuser or user.is_staff or "admin" in groups:
            roles.append("admin")
        if "publisher" in groups:
            roles.append("publisher")
        if "editor" in groups:
            roles.append("editor")
        actor = Principal(
            user_id=str(user.pk),
            username=user.get_username(),
            email=getattr(user, "email", "") or "",
            roles=tuple(dict.fromkeys(roles)),
            auth_source=request.session.get("auth_source", "django"),
            groups=groups,
        )
    else:
        actor = Principal(
            user_id="local-dev",
            username="local-dev",
            email="",
            roles=("admin",),
            auth_source="local-dev",
            groups=(),
        )

    return RequestContext(actor=actor, request_id=request_id, source_ip=source_ip)
