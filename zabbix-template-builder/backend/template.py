"""Core data model, validation and export for Zabbix templates.

The model is deliberately small but follows the Zabbix 6.0+ YAML/XML structure:

- template: metadata (name, description, groups)
- hosts: usually one host representing the template itself
- items: metrics collected from agents/SNMP/HTTP
- triggers: conditions based on item values
- macros: template-level variables

All functions accept and return plain Python dictionaries so the frontend can
send JSON without a serialization layer.
"""

from __future__ import annotations

import json
import re
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

try:
    import yaml
except ImportError:  # pragma: no cover - fallback message
    yaml = None


class TemplateBuilderError(ValueError):
    """Raised when a template or one of its entities is invalid."""


_ITEM_TYPES = {
    "Zabbix agent",
    "Zabbix agent (active)",
    "Simple check",
    "SNMP agent",
    "SNMP trap",
    "Script",
    "HTTP agent",
    "Dependent item",
    "Calculated",
    "External check",
    "Database monitor",
    "IPMI agent",
    "SSH agent",
    "TELNET agent",
    "JMX agent",
    "ODBC",
}

_TRIGGER_PRIORITIES = {
    "not classified": 0,
    "information": 1,
    "warning": 2,
    "average": 3,
    "high": 4,
    "disaster": 5,
}

_VALUE_TYPES = {"float": "0", "character": "1", "log": "2", "unsigned": "3", "text": "4"}
_DATA_TYPES = {"decimal": "0", "octal": "1", "hexadecimal": "2", "boolean": "3"}
_TRIGGER_FUNCTIONS = {"last": "last", "avg": "avg", "min": "min", "max": "max", "sum": "sum", "change": "change"}
_NAME_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,255}$")


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def _as_list(value: Any) -> List[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise TemplateBuilderError(message)


def _validate_name(value: Any, field: str) -> str:
    text = str(value or "").strip()
    _require(bool(text), f"{field} é obrigatório")
    _require(len(text) <= 255, f"{field} deve ter no máximo 255 caracteres")
    return text


def _validate_key(value: Any) -> str:
    text = str(value or "").strip()
    _require(bool(text), "key_ é obrigatório")
    _require(_NAME_RE.match(text) is not None, "key_ contém caracteres inválidos")
    return text


def _validate_macro(value: Any) -> str:
    text = str(value or "").strip()
    _require(text.startswith("{$") and text.endswith("}"), "macro deve começar com {$ e terminar com }")
    inner = text[2:-1]
    _require(bool(inner), "macro não pode ser vazia")
    _require(re.match(r"^[A-Z0-9_.]+$", inner) is not None, "macro contém caracteres inválidos")
    return text


def _normalize_interval(value: Any) -> str:
    text = str(value or "1m").strip()
    _require(bool(text), "intervalo não pode ser vazio")
    _require(re.match(r"^\d+[smhd]$", text) is not None, "intervalo deve ser como 30s, 5m, 1h ou 1d")
    return text


def _normalize_item(raw: Dict[str, Any]) -> Dict[str, Any]:
    _require(isinstance(raw, dict), "item inválido")
    item = deepcopy(raw)
    item["id"] = str(item.get("id") or _new_id("item"))
    item["name"] = _validate_name(item.get("name"), "Nome do item")
    item["key_"] = _validate_key(item.get("key_"))
    item["type"] = str(item.get("type") or "Zabbix agent")
    _require(item["type"] in _ITEM_TYPES, f"Tipo de item inválido: {item['type']}")
    item["value_type"] = str(item.get("value_type") or "unsigned")
    _require(item["value_type"] in _VALUE_TYPES, f"value_type inválido: {item['value_type']}")
    item["data_type"] = str(item.get("data_type") or "decimal")
    _require(item["data_type"] in _DATA_TYPES, f"data_type inválido: {item['data_type']}")
    item["interval"] = _normalize_interval(item.get("interval"))
    item["units"] = str(item.get("units") or "")
    item["description"] = str(item.get("description") or "")
    item["enabled"] = bool(item.get("enabled", True))
    item["history"] = str(item.get("history") or "90d")
    item["trends"] = str(item.get("trends") or "365d")
    return item


def _normalize_trigger(raw: Dict[str, Any], items: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    _require(isinstance(raw, dict), "trigger inválido")
    trigger = deepcopy(raw)
    trigger["id"] = str(trigger.get("id") or _new_id("trig"))
    trigger["name"] = _validate_name(trigger.get("name"), "Nome da trigger")
    trigger["priority"] = str(trigger.get("priority") or "warning")
    _require(trigger["priority"] in _TRIGGER_PRIORITIES, f"Prioridade inválida: {trigger['priority']}")
    trigger["expression"] = str(trigger.get("expression") or "").strip()
    _require(bool(trigger["expression"]), "Expressão da trigger é obrigatória")
    trigger["description"] = str(trigger.get("description") or "")
    trigger["enabled"] = bool(trigger.get("enabled", True))
    return trigger


def _normalize_macro(raw: Dict[str, Any]) -> Dict[str, Any]:
    _require(isinstance(raw, dict), "macro inválida")
    macro = deepcopy(raw)
    macro["id"] = str(macro.get("id") or _new_id("macro"))
    macro["macro"] = _validate_macro(macro.get("macro"))
    macro["value"] = str(macro.get("value") or "")
    macro["description"] = str(macro.get("description") or "")
    return macro


def validate_template(template: Dict[str, Any]) -> Dict[str, Any]:
    """Validate and normalize a template dictionary.

    Raises TemplateBuilderError with a human-friendly message on the first
    problem found. Returns a new normalized dictionary.
    """
    _require(isinstance(template, dict), "template deve ser um objeto")
    result = deepcopy(template)
    result["name"] = _validate_name(result.get("name"), "Nome do template")
    result["description"] = str(result.get("description") or "")
    result["version"] = str(result.get("version") or "6.0")
    result.setdefault("id", str(uuid.uuid4()))
    result["updated_at"] = _now_iso()

    groups = result.get("groups") or []
    _require(isinstance(groups, list), "groups deve ser uma lista")
    result["groups"] = [str(g).strip() for g in groups if str(g).strip()]

    raw_items = result.get("items") or []
    _require(isinstance(raw_items, list), "items deve ser uma lista")
    items = [_normalize_item(i) for i in raw_items]
    keys = [i["key_"] for i in items]
    _require(len(keys) == len(set(keys)), "Existem items com key_ duplicada")
    result["items"] = items

    raw_triggers = result.get("triggers") or []
    _require(isinstance(raw_triggers, list), "triggers deve ser uma lista")
    result["triggers"] = [_normalize_trigger(t, items) for t in raw_triggers]

    raw_macros = result.get("macros") or []
    _require(isinstance(raw_macros, list), "macros deve ser uma lista")
    macros = [_normalize_macro(m) for m in raw_macros]
    macro_names = [m["macro"] for m in macros]
    _require(len(macro_names) == len(set(macro_names)), "Existem macros duplicadas")
    result["macros"] = macros

    return result


def build_template(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Alias for validate_template, kept for a clear public API."""
    return validate_template(raw)


def _template_to_zabbix_yaml(template: Dict[str, Any]) -> str:
    if yaml is None:  # pragma: no cover
        raise TemplateBuilderError("PyYAML não está instalado. Instale com pip install pyyaml")

    zabbix: Dict[str, Any] = {
        "zabbix_export": {
            "version": template.get("version", "6.0"),
            "date": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "groups": [{"name": g} for g in template.get("groups", [])],
            "templates": [
                {
                    "uuid": str(template.get("id", uuid.uuid4())),
                    "template": template["name"],
                    "name": template["name"],
                    "description": template.get("description", ""),
                    "groups": [{"name": g} for g in template.get("groups", [])],
                    "items": [
                        {
                            "uuid": item["id"],
                            "name": item["name"],
                            "type": _item_type_to_zabbix(item["type"]),
                            "key": item["key_"],
                            "delay": item["interval"],
                            "history": item["history"],
                            "trends": item["trends"],
                            "value_type": _VALUE_TYPES[item["value_type"]],
                            "data_type": _DATA_TYPES[item["data_type"]],
                            "units": item["units"],
                            "description": item["description"],
                            "status": "ENABLED" if item["enabled"] else "DISABLED",
                        }
                        for item in template.get("items", [])
                    ],
                    "triggers": [
                        {
                            "uuid": trigger["id"],
                            "expression": trigger["expression"],
                            "name": trigger["name"],
                            "priority": _TRIGGER_PRIORITIES[trigger["priority"]],
                            "description": trigger["description"],
                            "status": "ENABLED" if trigger["enabled"] else "DISABLED",
                        }
                        for trigger in template.get("triggers", [])
                    ],
                    "macros": [
                        {"macro": m["macro"], "value": m["value"], "description": m["description"]}
                        for m in template.get("macros", [])
                    ],
                }
            ],
        }
    }
    return yaml.safe_dump(zabbix, sort_keys=False, allow_unicode=True)


def _item_type_to_zabbix(item_type: str) -> str:
    mapping = {
        "Zabbix agent": "ZABBIX",
        "Zabbix agent (active)": "ZABBIX_ACTIVE",
        "Simple check": "SIMPLE",
        "SNMP agent": "SNMP_AGENT",
        "SNMP trap": "SNMP_TRAP",
        "Script": "SCRIPT",
        "HTTP agent": "HTTP_AGENT",
        "Dependent item": "DEPENDENT",
        "Calculated": "CALCULATED",
        "External check": "EXTERNAL",
        "Database monitor": "DB_MONITOR",
        "IPMI agent": "IPMI",
        "SSH agent": "SSH",
        "TELNET agent": "TELNET",
        "JMX agent": "JMX",
        "ODBC": "ODBC",
    }
    return mapping[item_type]


def _xml_escape(value: Any) -> str:
    text = "" if value is None else str(value)
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _template_to_zabbix_xml(template: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append('<?xml version="1.0" encoding="UTF-8"?>')
    lines.append("<zabbix_export>")
    lines.append(f"  <version>{_xml_escape(template.get('version', '6.0'))}</version>")
    lines.append(f"  <date>{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}</date>")
    lines.append("  <groups>")
    for group in template.get("groups", []):
        lines.append(f"    <group><name>{_xml_escape(group)}</name></group>")
    lines.append("  </groups>")
    lines.append("  <templates>")
    lines.append("    <template>")
    lines.append(f"      <uuid>{_xml_escape(template.get('id', uuid.uuid4()))}</uuid>")
    lines.append(f"      <template>{_xml_escape(template['name'])}</template>")
    lines.append(f"      <name>{_xml_escape(template['name'])}</name>")
    lines.append(f"      <description>{_xml_escape(template.get('description', ''))}</description>")
    lines.append("      <groups>")
    for group in template.get("groups", []):
        lines.append(f"        <group><name>{_xml_escape(group)}</name></group>")
    lines.append("      </groups>")
    lines.append("      <items>")
    for item in template.get("items", []):
        lines.append("        <item>")
        lines.append(f"          <uuid>{_xml_escape(item['id'])}</uuid>")
        lines.append(f"          <name>{_xml_escape(item['name'])}</name>")
        lines.append(f"          <type>{_xml_escape(_item_type_to_zabbix(item['type']))}</type>")
        lines.append(f"          <key>{_xml_escape(item['key_'])}</key>")
        lines.append(f"          <delay>{_xml_escape(item['interval'])}</delay>")
        lines.append(f"          <history>{_xml_escape(item['history'])}</history>")
        lines.append(f"          <trends>{_xml_escape(item['trends'])}</trends>")
        lines.append(f"          <value_type>{_VALUE_TYPES[item['value_type']]}</value_type>")
        lines.append(f"          <data_type>{_DATA_TYPES[item['data_type']]}</data_type>")
        lines.append(f"          <units>{_xml_escape(item['units'])}</units>")
        lines.append(f"          <description>{_xml_escape(item['description'])}</description>")
        lines.append(f"          <status>{'ENABLED' if item['enabled'] else 'DISABLED'}</status>")
        lines.append("        </item>")
    lines.append("      </items>")
    lines.append("      <triggers>")
    for trigger in template.get("triggers", []):
        lines.append("        <trigger>")
        lines.append(f"          <uuid>{_xml_escape(trigger['id'])}</uuid>")
        lines.append(f"          <expression>{_xml_escape(trigger['expression'])}</expression>")
        lines.append(f"          <name>{_xml_escape(trigger['name'])}</name>")
        lines.append(f"          <priority>{_TRIGGER_PRIORITIES[trigger['priority']]}</priority>")
        lines.append(f"          <description>{_xml_escape(trigger['description'])}</description>")
        lines.append(f"          <status>{'ENABLED' if trigger['enabled'] else 'DISABLED'}</status>")
        lines.append("        </trigger>")
    lines.append("      </triggers>")
    lines.append("      <macros>")
    for macro in template.get("macros", []):
        lines.append("        <macro>")
        lines.append(f"          <macro>{_xml_escape(macro['macro'])}</macro>")
        lines.append(f"          <value>{_xml_escape(macro['value'])}</value>")
        lines.append(f"          <description>{_xml_escape(macro['description'])}</description>")
        lines.append("        </macro>")
    lines.append("      </macros>")
    lines.append("    </template>")
    lines.append("  </templates>")
    lines.append("</zabbix_export>")
    return "\n".join(lines) + "\n"


def export_yaml(template: Dict[str, Any]) -> str:
    return _template_to_zabbix_yaml(validate_template(template))


def export_xml(template: Dict[str, Any]) -> str:
    return _template_to_zabbix_xml(validate_template(template))


class TemplateRepository:
    """In-memory + JSON file persistence for templates.

    A simple repository is enough for a local graphical builder. It keeps the
    latest state in memory and mirrors it to disk so a browser refresh does not
    lose work.
    """

    def __init__(self, storage_path: Optional[Path | str] = None):
        self.storage_path = Path(storage_path) if storage_path else Path(__file__).resolve().parent.parent / "templates" / "store.json"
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
        return self._items.get(template_id)

    def create(self, raw: Dict[str, Any]) -> Dict[str, Any]:
        template = validate_template(raw)
        template_id = template.get("id") or str(uuid.uuid4())
        if template_id in self._items:
            raise TemplateBuilderError("Já existe um template com este id")
        template["id"] = template_id
        self._items[template_id] = template
        self._save()
        return template

    def update(self, template_id: str, raw: Dict[str, Any]) -> Dict[str, Any]:
        _require(template_id in self._items, "Template não encontrado")
        data = deepcopy(raw)
        data["id"] = template_id
        template = validate_template(data)
        self._items[template_id] = template
        self._save()
        return template

    def delete(self, template_id: str) -> bool:
        if template_id not in self._items:
            return False
        del self._items[template_id]
        self._save()
        return True
