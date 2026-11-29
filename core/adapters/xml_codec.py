"""XML export and import codec for Zabbix 6.0, 6.4 and 7.0 templates."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Tuple

from ..ir import TemplateBuilderError
from .zabbix_schema import build_zabbix_export_dict, parse_zabbix_export_dict

# Mapping of list container tag -> singular child element tag in Zabbix XML schema
_LIST_ITEM_TAGS = {
    "groups": "group",
    "template_groups": "template_group",
    "templates": "template",
    "items": "item",
    "triggers": "trigger",
    "macros": "macro",
    "tags": "tag",
    "preprocessing": "step",
    "parameters": "parameter",
    "headers": "header",
    "dependencies": "dependency",
    "discovery_rules": "discovery_rule",
    "conditions": "condition",
    "item_prototypes": "item_prototype",
    "trigger_prototypes": "trigger_prototype",
}

_LIST_CONTAINER_TAGS = set(_LIST_ITEM_TAGS.keys())


def _append_xml(parent: ET.Element, key: str, value: Any) -> None:
    if isinstance(value, dict):
        elem = ET.SubElement(parent, key)
        for k, v in value.items():
            _append_xml(elem, k, v)
    elif isinstance(value, list):
        container = ET.SubElement(parent, key)
        child_tag = _LIST_ITEM_TAGS.get(key, "entry")
        for item in value:
            if isinstance(item, dict):
                child = ET.SubElement(container, child_tag)
                for k, v in item.items():
                    _append_xml(child, k, v)
            else:
                child = ET.SubElement(container, child_tag)
                child.text = "" if item is None else str(item)
    else:
        elem = ET.SubElement(parent, key)
        elem.text = "" if value is None else str(value)


def export_xml(template: Dict[str, Any], *, target_version: Optional[str] = None) -> str:
    payload = build_zabbix_export_dict(template, target_version=target_version)
    root = ET.Element("zabbix_export")
    for k, v in payload["zabbix_export"].items():
        _append_xml(root, k, v)
    ET.indent(root, space="    ")
    xml_body = ET.tostring(root, encoding="unicode")
    return f'<?xml version="1.0" encoding="UTF-8"?>\n{xml_body}\n'


def _xml_elem_to_python(elem: ET.Element) -> Any:
    children = list(elem)
    if not children:
        return (elem.text or "").strip()

    if elem.tag in _LIST_CONTAINER_TAGS:
        expected_child = _LIST_ITEM_TAGS[elem.tag]
        # Disambiguate `<tag>` inside `<tags>` (which is a dict `{tag, value}`) vs `<tags>` list
        if all(c.tag == expected_child for c in children):
            return [_xml_elem_to_python(c) for c in children]

    result: Dict[str, Any] = {}
    for child in children:
        val = _xml_elem_to_python(child)
        if child.tag in result:
            existing = result[child.tag]
            if isinstance(existing, list):
                existing.append(val)
            else:
                result[child.tag] = [existing, val]
        else:
            result[child.tag] = val
    return result


def import_xml(raw_xml: str) -> Tuple[Dict[str, Any], List[str]]:
    if not raw_xml or not raw_xml.strip():
        raise TemplateBuilderError("Conteúdo XML vazio", code="invalid_import")
    try:
        root = ET.fromstring(raw_xml)
    except ET.ParseError as exc:
        raise TemplateBuilderError(f"XML inválido: {exc}", code="invalid_import") from exc
    if root.tag != "zabbix_export":
        raise TemplateBuilderError("XML não possui raiz <zabbix_export>", code="invalid_import")
    data = {"zabbix_export": _xml_elem_to_python(root)}
    return parse_zabbix_export_dict(data)
