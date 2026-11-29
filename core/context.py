"""Execution context, identity (Principal), environment profiles and audit contracts.

These lightweight protocols and dataclasses ensure the core domain is ready for
local/LDAP/OIDC/SAML authentication, RBAC, multi-environment safety and auditing
without coupling to Django or any specific database.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Protocol


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass(frozen=True)
class Principal:
    """Authenticated (or local-dev) actor executing an operation."""

    user_id: str = "local-dev"
    username: str = "local-dev"
    email: str = ""
    roles: tuple[str, ...] = ("admin",)
    auth_source: str = "local-dev"
    groups: tuple[str, ...] = ()

    def has_role(self, role: str) -> bool:
        return "admin" in self.roles or role in self.roles


@dataclass(frozen=True)
class RequestContext:
    """Carries actor identity and request correlation across domain services."""

    actor: Principal = field(default_factory=Principal)
    request_id: str = field(default_factory=lambda: uuid.uuid4().hex[:16])
    source_ip: str = ""


@dataclass(frozen=True)
class EnvironmentProfile:
    """Policy descriptor for a target Zabbix environment (lab, homolog, prod)."""

    name: str
    kind: str  # "lab" | "homolog" | "prod"
    base_url: str
    zabbix_version: str = "7.0"
    require_dry_run: bool = True
    allow_direct_import: bool = False
    verify_tls: bool = True

    def can_import(self, actor: Principal) -> bool:
        if self.kind == "prod":
            return self.allow_direct_import and actor.has_role("publisher")
        if self.kind == "homolog":
            return actor.has_role("editor") or actor.has_role("publisher")
        return True


@dataclass(frozen=True)
class AuditEvent:
    """Structured audit trail entry."""

    action: str
    target_type: str
    target_id: str
    actor_username: str
    actor_source: str
    request_id: str
    timestamp: str = field(default_factory=utc_now_iso)
    metadata: Dict[str, Any] = field(default_factory=dict)


class AuditLogger(Protocol):
    def record(self, event: AuditEvent) -> None: ...

    def recent(self, limit: int = 50) -> List[Dict[str, Any]]: ...


class JsonlAuditLogger:
    """File-backed JSONL audit logger for CLI/non-Django usage."""

    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def record(self, event: AuditEvent) -> None:
        line = json.dumps(
            {
                "timestamp": event.timestamp,
                "action": event.action,
                "target_type": event.target_type,
                "target_id": event.target_id,
                "actor_username": event.actor_username,
                "actor_source": event.actor_source,
                "request_id": event.request_id,
                "metadata": event.metadata,
            },
            ensure_ascii=False,
        )
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")

    def recent(self, limit: int = 50) -> List[Dict[str, Any]]:
        if not self.path.exists():
            return []
        lines = self.path.read_text(encoding="utf-8").splitlines()
        out: List[Dict[str, Any]] = []
        for raw in reversed(lines[-limit:]):
            try:
                out.append(json.loads(raw))
            except json.JSONDecodeError:
                continue
        return out
