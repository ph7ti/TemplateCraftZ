"""Abstract repository protocol + JSON file fallback implementation."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, List, Optional, Protocol

from .context import RequestContext
from .ir import TemplateBuilderError, normalize_template


class TemplateRepository(Protocol):
    def list(self) -> List[Dict[str, Any]]: ...

    def get(self, template_id: str) -> Optional[Dict[str, Any]]: ...

    def create(self, raw: Dict[str, Any], ctx: Optional[RequestContext] = None) -> Dict[str, Any]: ...

    def update(self, template_id: str, raw: Dict[str, Any], ctx: Optional[RequestContext] = None) -> Dict[str, Any]: ...

    def delete(self, template_id: str, ctx: Optional[RequestContext] = None) -> bool: ...


class JsonFileRepository:
    """Lightweight JSON-backed repository kept for CLI/standalone tests."""

    def __init__(self, storage_path: Optional[Path | str] = None):
        self.storage_path = (
            Path(storage_path)
            if storage_path
            else Path(__file__).resolve().parent.parent / "templates" / "store.json"
        )
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        self._items: Dict[str, Dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        if not self.storage_path.exists():
            return
        try:
            data = json.loads(self.storage_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if isinstance(data, dict):
            self._items = {str(k): v for k, v in data.items() if isinstance(v, dict)}

    def _save(self) -> None:
        self.storage_path.write_text(json.dumps(self._items, ensure_ascii=False, indent=2), encoding="utf-8")

    def list(self) -> List[Dict[str, Any]]:
        return sorted(self._items.values(), key=lambda t: t.get("updated_at", ""), reverse=True)

    def get(self, template_id: str) -> Optional[Dict[str, Any]]:
        item = self._items.get(template_id)
        return deepcopy(item) if item else None

    def create(self, raw: Dict[str, Any], ctx: Optional[RequestContext] = None) -> Dict[str, Any]:
        template = normalize_template(raw)
        tid = template["id"]
        if tid in self._items:
            raise TemplateBuilderError("Já existe um template com este id", field="id")
        if ctx:
            template["created_by"] = ctx.actor.username
            template["updated_by"] = ctx.actor.username
        self._items[tid] = template
        self._save()
        return deepcopy(template)

    def update(self, template_id: str, raw: Dict[str, Any], ctx: Optional[RequestContext] = None) -> Dict[str, Any]:
        if template_id not in self._items:
            raise TemplateBuilderError("Template não encontrado", field="id", code="not_found")
        data = deepcopy(raw)
        data["id"] = template_id
        data["uuid"] = template_id
        template = normalize_template(data)
        if ctx:
            template["updated_by"] = ctx.actor.username
        self._items[template_id] = template
        self._save()
        return deepcopy(template)

    def delete(self, template_id: str, ctx: Optional[RequestContext] = None) -> bool:
        if template_id not in self._items:
            return False
        del self._items[template_id]
        self._save()
        return True
