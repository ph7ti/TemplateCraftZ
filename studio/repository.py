"""Django ORM implementations of core.repository.TemplateRepository and core.context.AuditLogger."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List, Optional

from django.db import transaction

from core.context import AuditEvent, RequestContext
from core.ir import TemplateBuilderError, normalize_template, zabbix_uuid
from .models import AuditLogEntry, TemplateRevision, ZabbixTemplate

VALID_CATEGORIES = {c[0] for c in ZabbixTemplate.CATEGORY_CHOICES}
VALID_STATUSES = {s[0] for s in ZabbixTemplate.STATUS_CHOICES}


def _infer_category(raw: Dict[str, Any], ir: Dict[str, Any]) -> str:
    explicit = str(raw.get("category") or "").strip().lower()
    if explicit in VALID_CATEGORIES:
        return explicit
    haystack = " ".join([
        str(ir.get("name") or ""),
        str(ir.get("description") or ""),
        " ".join(ir.get("groups") or []),
    ]).lower()
    if any(k in haystack for k in ("linux", "ubuntu", "debian", "proxmox", "alpine", "rhel", "centos")):
        return "linux"
    if any(k in haystack for k in ("windows", "win ", "active directory", "iis", "mssql")):
        return "windows"
    if any(k in haystack for k in ("snmp", "switch", "router", "firewall", "ups", "nobreak", "network")):
        return "network"
    if any(k in haystack for k in ("http", "api", "rest", "web", "tls", "ssl", "saas", "nginx")):
        return "web"
    if any(k in haystack for k in ("postgres", "mysql", "mariadb", "oracle", "mongo", "redis", "database", "db")):
        return "database"
    return "custom"


def _normalize_tags(raw_tags: Any) -> List[str]:
    if isinstance(raw_tags, str):
        items = [t.strip() for t in raw_tags.split(",")]
    elif isinstance(raw_tags, list):
        items = [str(t).strip() for t in raw_tags]
    else:
        return []
    seen: set[str] = set()
    out: List[str] = []
    for t in items:
        if t and t.lower() not in seen:
            seen.add(t.lower())
            out.append(t[:40])
    return out[:20]


class DjangoAuditLogger:
    def record(self, event: AuditEvent) -> None:
        AuditLogEntry.objects.create(
            action=event.action,
            target_type=event.target_type,
            target_id=event.target_id,
            actor_username=event.actor_username,
            actor_source=event.actor_source,
            request_id=event.request_id,
            metadata=event.metadata,
        )

    def recent(self, limit: int = 50) -> List[Dict[str, Any]]:
        entries = AuditLogEntry.objects.all()[:limit]
        return [
            {
                "timestamp": e.created_at.isoformat(),
                "action": e.action,
                "target_type": e.target_type,
                "target_id": e.target_id,
                "actor_username": e.actor_username,
                "actor_source": e.actor_source,
                "request_id": e.request_id,
                "metadata": e.metadata,
            }
            for e in entries
        ]


class DjangoTemplateRepository:
    """Persists canonical templates and immutable revision snapshots via Django ORM."""

    def _serialize(self, obj: ZabbixTemplate) -> Dict[str, Any]:
        payload = deepcopy(obj.payload)
        payload["id"] = obj.id
        payload["uuid"] = obj.id
        payload["revision"] = obj.revision
        payload["category"] = obj.category
        payload["tags"] = list(obj.tags or [])
        payload["is_favorite"] = bool(obj.is_favorite)
        payload["approval_status"] = obj.approval_status
        payload["created_by"] = obj.created_by
        payload["updated_by"] = obj.updated_by
        payload["updated_at"] = obj.updated_at.isoformat()
        return payload

    def list(
        self,
        *,
        q: str = "",
        category: str = "",
        tag: str = "",
        favorite: bool = False,
        status: str = "",
    ) -> List[Dict[str, Any]]:
        qs = ZabbixTemplate.objects.all()
        if category and category in VALID_CATEGORIES:
            qs = qs.filter(category=category)
        if favorite:
            qs = qs.filter(is_favorite=True)
        if status and status in VALID_STATUSES:
            qs = qs.filter(approval_status=status)

        results = [self._serialize(obj) for obj in qs]
        q_low = str(q or "").strip().lower()
        tag_low = str(tag or "").strip().lower()
        if q_low:
            results = [
                r for r in results
                if q_low in str(r.get("name", "")).lower()
                or q_low in str(r.get("description", "")).lower()
                or q_low in str(r.get("category", "")).lower()
                or any(q_low in str(t).lower() for t in (r.get("tags") or []))
            ]
        if tag_low:
            results = [r for r in results if any(tag_low == str(t).lower() for t in (r.get("tags") or []))]
        # Favorites first, then most recently updated
        results.sort(key=lambda r: (0 if r.get("is_favorite") else 1, ""), reverse=False)
        return results

    def get(self, template_id: str) -> Optional[Dict[str, Any]]:
        try:
            obj = ZabbixTemplate.objects.get(pk=template_id)
        except ZabbixTemplate.DoesNotExist:
            return None
        return self._serialize(obj)

    def list_revisions(self, template_id: str) -> List[Dict[str, Any]]:
        revs = TemplateRevision.objects.filter(template_id=template_id)
        return [
            {
                "revision": r.revision,
                "changed_by": r.changed_by,
                "note": r.note,
                "created_at": r.created_at.isoformat(),
            }
            for r in revs
        ]

    def get_revision(self, template_id: str, revision_number: int) -> Optional[Dict[str, Any]]:
        try:
            rev = TemplateRevision.objects.get(template_id=template_id, revision=revision_number)
        except TemplateRevision.DoesNotExist:
            return None
        return {
            "revision": rev.revision,
            "changed_by": rev.changed_by,
            "note": rev.note,
            "created_at": rev.created_at.isoformat(),
            "payload": deepcopy(rev.payload),
        }

    @transaction.atomic
    def restore_revision(
        self,
        template_id: str,
        revision_number: int,
        ctx: Optional[RequestContext] = None,
    ) -> Dict[str, Any]:
        rev = self.get_revision(template_id, revision_number)
        if rev is None:
            raise TemplateBuilderError(
                f"Revisão {revision_number} não encontrada para este template",
                field="revision",
                code="not_found",
            )
        return self.update(
            template_id,
            rev["payload"],
            ctx=ctx,
            note=f"Restaurado da revisão {revision_number}",
        )

    @transaction.atomic
    def create(self, raw: Dict[str, Any], ctx: Optional[RequestContext] = None, *, note: str = "Criação inicial") -> Dict[str, Any]:
        ir = normalize_template(raw)
        tid = ir["id"]
        if ZabbixTemplate.objects.filter(pk=tid).exists():
            raise TemplateBuilderError("Já existe um template com este id", field="id")

        actor = ctx.actor.username if ctx else "local-dev"
        obj = ZabbixTemplate.objects.create(
            id=tid,
            name=ir["name"],
            technical_name=ir["template"],
            description=ir["description"],
            target_version=ir["version"],
            schema_version=ir["schema_version"],
            revision=1,
            category=_infer_category(raw, ir),
            tags=_normalize_tags(raw.get("tags")),
            is_favorite=bool(raw.get("is_favorite", False)),
            approval_status=raw.get("approval_status") if raw.get("approval_status") in VALID_STATUSES else "draft",
            payload=ir,
            created_by=actor,
            updated_by=actor,
        )
        TemplateRevision.objects.create(
            template=obj,
            revision=1,
            payload=ir,
            changed_by=actor,
            note=note,
        )
        return self._serialize(obj)

    @transaction.atomic
    def update(self, template_id: str, raw: Dict[str, Any], ctx: Optional[RequestContext] = None, *, note: str = "") -> Dict[str, Any]:
        try:
            obj = ZabbixTemplate.objects.select_for_update().get(pk=template_id)
        except ZabbixTemplate.DoesNotExist as exc:
            raise TemplateBuilderError("Template não encontrado", field="id", code="not_found") from exc

        data = deepcopy(raw)
        data["id"] = template_id
        data["uuid"] = template_id
        ir = normalize_template(data)
        actor = ctx.actor.username if ctx else "local-dev"

        obj.name = ir["name"]
        obj.technical_name = ir["template"]
        obj.description = ir["description"]
        obj.target_version = ir["version"]
        obj.schema_version = ir["schema_version"]
        if "category" in raw and str(raw.get("category") or "").strip().lower() in VALID_CATEGORIES:
            obj.category = str(raw["category"]).strip().lower()
        if "tags" in raw:
            obj.tags = _normalize_tags(raw.get("tags"))
        if "is_favorite" in raw:
            obj.is_favorite = bool(raw.get("is_favorite"))
        if "approval_status" in raw and raw.get("approval_status") in VALID_STATUSES:
            obj.approval_status = str(raw["approval_status"])
        obj.revision += 1
        obj.payload = ir
        obj.updated_by = actor
        obj.save()

        TemplateRevision.objects.create(
            template=obj,
            revision=obj.revision,
            payload=ir,
            changed_by=actor,
            note=note or f"Atualização rev {obj.revision}",
        )
        return self._serialize(obj)

    @transaction.atomic
    def update_catalog_meta(
        self,
        template_id: str,
        meta: Dict[str, Any],
        ctx: Optional[RequestContext] = None,
    ) -> Dict[str, Any]:
        try:
            obj = ZabbixTemplate.objects.select_for_update().get(pk=template_id)
        except ZabbixTemplate.DoesNotExist as exc:
            raise TemplateBuilderError("Template não encontrado", field="id", code="not_found") from exc

        if "category" in meta:
            cat = str(meta.get("category") or "").strip().lower()
            if cat not in VALID_CATEGORIES:
                raise TemplateBuilderError(f"Categoria inválida: {cat}", field="category")
            obj.category = cat
        if "tags" in meta:
            obj.tags = _normalize_tags(meta.get("tags"))
        if "is_favorite" in meta:
            obj.is_favorite = bool(meta.get("is_favorite"))
        if "approval_status" in meta:
            st = str(meta.get("approval_status") or "").strip().lower()
            if st not in VALID_STATUSES:
                raise TemplateBuilderError(f"Status inválido: {st}", field="approval_status")
            obj.approval_status = st
        if ctx:
            obj.updated_by = ctx.actor.username
        obj.save()
        return self._serialize(obj)

    @transaction.atomic
    def clone(
        self,
        template_id: str,
        *,
        new_name: str = "",
        ctx: Optional[RequestContext] = None,
    ) -> Dict[str, Any]:
        source = self.get(template_id)
        if source is None:
            raise TemplateBuilderError("Template origem não encontrado para clonagem", field="id", code="not_found")

        cloned = deepcopy(source)
        target_name = str(new_name or "").strip() or f"{source['name']} (Cópia)"
        new_tid = zabbix_uuid()
        cloned["id"] = new_tid
        cloned["uuid"] = new_tid
        cloned["name"] = target_name
        cloned["template"] = target_name
        cloned["approval_status"] = "draft"
        cloned["is_favorite"] = False

        # Regenerate entity UUIDs cleanly so the clone is 100% independent in Zabbix
        for item in cloned.get("items", []):
            nid = zabbix_uuid()
            item["id"] = nid
            item["uuid"] = nid
        for trig in cloned.get("triggers", []):
            nid = zabbix_uuid()
            trig["id"] = nid
            trig["uuid"] = nid
        for rule in cloned.get("discovery_rules", []):
            nid = zabbix_uuid()
            rule["id"] = nid
            rule["uuid"] = nid
            for ip in rule.get("item_prototypes", []):
                ip_id = zabbix_uuid()
                ip["id"] = ip_id
                ip["uuid"] = ip_id
            for tp in rule.get("trigger_prototypes", []):
                tp_id = zabbix_uuid()
                tp["id"] = tp_id
                tp["uuid"] = tp_id
        for macro in cloned.get("macros", []):
            macro["id"] = zabbix_uuid()

        return self.create(cloned, ctx=ctx, note=f"Clonado de '{source['name']}'")

    @transaction.atomic
    def delete(self, template_id: str, ctx: Optional[RequestContext] = None) -> bool:
        deleted, _ = ZabbixTemplate.objects.filter(pk=template_id).delete()
        return deleted > 0
