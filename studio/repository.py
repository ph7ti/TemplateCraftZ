"""Django ORM implementations of core.repository.TemplateRepository and core.context.AuditLogger."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List, Optional

from django.db import transaction

from core.context import AuditEvent, RequestContext
from core.ir import TemplateBuilderError, normalize_template
from .models import AuditLogEntry, TemplateRevision, ZabbixTemplate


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
        payload["created_by"] = obj.created_by
        payload["updated_by"] = obj.updated_by
        payload["updated_at"] = obj.updated_at.isoformat()
        return payload

    def list(self) -> List[Dict[str, Any]]:
        return [self._serialize(obj) for obj in ZabbixTemplate.objects.all()]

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
    def delete(self, template_id: str, ctx: Optional[RequestContext] = None) -> bool:
        deleted, _ = ZabbixTemplate.objects.filter(pk=template_id).delete()
        return deleted > 0
