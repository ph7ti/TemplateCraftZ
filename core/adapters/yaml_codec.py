"""YAML export and import codec for Zabbix 6.0, 6.4 and 7.0 templates."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import yaml

from ..ir import TemplateBuilderError
from .zabbix_schema import build_zabbix_export_dict, parse_zabbix_export_dict


def export_yaml(template: Dict[str, Any], *, target_version: Optional[str] = None) -> str:
    payload = build_zabbix_export_dict(template, target_version=target_version)
    return yaml.safe_dump(payload, sort_keys=False, allow_unicode=True, width=140)


def import_yaml(raw_yaml: str) -> Tuple[Dict[str, Any], List[str]]:
    if not raw_yaml or not raw_yaml.strip():
        raise TemplateBuilderError("Conteúdo YAML vazio", code="invalid_import")
    try:
        parsed = yaml.safe_load(raw_yaml)
    except yaml.YAMLError as exc:
        raise TemplateBuilderError(f"YAML inválido: {exc}", code="invalid_import") from exc
    return parse_zabbix_export_dict(parsed)
