"""Canonical Intermediate Representation (IR) for Zabbix Templates.

Independent of Zabbix version (6.0 LTS, 6.4, 7.0 LTS) and web framework.
Supports:
- Items (including Dependent items, HTTP Agent, SNMP, Script, Preprocessing, Tags)
- Triggers (recovery_mode, recovery_expression, manual_close, opdata, tags, dependencies, builder_meta)
- Macros (TEXT, SECRET_TEXT, VAULT)
- Discovery Rules (LLD with filters, item prototypes and trigger prototypes)
- Flow graph layout (`flow_layout`) for the 3 synchronized editing modes (Block, Guided Visual, Advanced)
"""

from __future__ import annotations

import uuid
from copy import deepcopy
from typing import Any, Dict, List, Optional

from .context import utc_now_iso
from .validator import (
    is_valid_zabbix_uuid,
    validate_interval,
    validate_macro_name,
    validate_storage_period,
    validate_zabbix_key,
)

SCHEMA_VERSION = 1
SUPPORTED_VERSIONS = ("6.0", "6.4", "7.0")
_UUID_NAMESPACE = uuid.UUID("7f3b54e2-6a4b-4b5a-a205-2d5d0f270f11")


class TemplateBuilderError(ValueError):
    """Raised when a template or one of its entities fails domain validation."""

    def __init__(self, message: str, *, field: str = "", code: str = "validation_error"):
        super().__init__(message)
        self.field = field
        self.code = code


ITEM_TYPES = (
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
    "Zabbix trapper",
    "Zabbix internal",
    "Browser",
)

VALUE_TYPES = ("unsigned", "float", "character", "log", "text")
TRIGGER_PRIORITIES = ("not classified", "information", "warning", "average", "high", "disaster")
RECOVERY_MODES = ("expression", "recovery_expression", "none")
MACRO_TYPES = ("text", "secret", "vault")
PREPROCESSING_TYPES = (
    "JSONPATH",
    "REGEX",
    "XMLPATH",
    "JAVASCRIPT",
    "MULTIPLIER",
    "CHANGE_PER_SECOND",
    "SIMPLE_CHANGE",
    "DISCARD_UNCHANGED",
    "DISCARD_UNCHANGED_HEARTBEAT",
    "TRIM",
    "RTRIM",
    "LTRIM",
    "STR_REPLACE",
    "CHECK_JSON_ERROR",
    "CHECK_REGEX_ERROR",
    "PROMETHEUS_PATTERN",
    "SNMP_WALK_VALUE",
    "SNMP_WALK_TO_JSON",
)
FILTER_EVALTYPES = ("AND_OR", "AND", "OR", "FORMULA")
FILTER_OPERATORS = ("MATCHES_REGEX", "NOT_MATCHES_REGEX", "EXISTS", "NOT_EXISTS")


def zabbix_uuid(seed: Optional[str] = None) -> str:
    """Return a Zabbix-compliant 32-char lowercase hex RFC-4122 UUIDv4 without hyphens.

    Zabbix 6.0+ strictly validates UUIDv4 version/variant nibbles on `configuration.import`.
    Deterministic seeds (e.g. template group names) derive bytes via SHA-1 and force
    RFC-4122 v4 version/variant bits so they remain both stable and valid UUIDv4.
    """
    if seed is None:
        return uuid.uuid4().hex
    cleaned = str(seed).strip().lower().replace("-", "")
    if is_valid_zabbix_uuid(cleaned):
        return cleaned
    raw = bytearray(uuid.uuid5(_UUID_NAMESPACE, str(seed)).bytes)
    raw[6] = (raw[6] & 0x0F) | 0x40  # version 4
    raw[8] = (raw[8] & 0x3F) | 0x80  # RFC 4122 variant
    return uuid.UUID(bytes=bytes(raw)).hex


def _require(condition: bool, message: str, *, field: str = "", code: str = "validation_error") -> None:
    if not condition:
        raise TemplateBuilderError(message, field=field, code=code)


def _validate_name(value: Any, label: str, field: str) -> str:
    text = str(value or "").strip()
    _require(bool(text), f"{label} é obrigatório", field=field)
    _require(len(text) <= 255, f"{label} deve ter no máximo 255 caracteres", field=field)
    return text


def _normalize_tags(raw: Any) -> List[Dict[str, str]]:
    if not raw:
        return []
    _require(isinstance(raw, list), "tags deve ser uma lista", field="tags")
    result: List[Dict[str, str]] = []
    for entry in raw:
        if isinstance(entry, dict):
            tag = str(entry.get("tag") or "").strip()
            value = str(entry.get("value") or "").strip()
            if tag:
                result.append({"tag": tag, "value": value})
    return result


def _normalize_preprocessing(raw: Any) -> List[Dict[str, Any]]:
    if not raw:
        return []
    _require(isinstance(raw, list), "preprocessing deve ser uma lista", field="preprocessing")
    steps: List[Dict[str, Any]] = []
    for idx, step in enumerate(raw):
        _require(isinstance(step, dict), f"Passo de preprocessing #{idx + 1} inválido", field="preprocessing")
        stype = str(step.get("type") or "").strip().upper()
        _require(
            stype in PREPROCESSING_TYPES,
            f"Tipo de preprocessing inválido: {stype}",
            field=f"preprocessing[{idx}].type",
        )
        params = step.get("parameters")
        if params is None:
            params = []
        elif not isinstance(params, list):
            params = [str(params)]
        else:
            params = [str(p) for p in params]
        entry: Dict[str, Any] = {
            "type": stype,
            "parameters": params,
        }
        error_handler = str(step.get("error_handler") or "").strip().upper()
        if error_handler in {"ORIGINAL_ERROR", "DISCARD_VALUE", "CUSTOM_VALUE", "CUSTOM_ERROR"}:
            entry["error_handler"] = error_handler
            if "error_handler_params" in step:
                entry["error_handler_params"] = str(step.get("error_handler_params") or "")
        steps.append(entry)
    return steps


def _normalize_http(raw: Any) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    headers_raw = raw.get("headers") or []
    headers: List[Dict[str, str]] = []
    if isinstance(headers_raw, list):
        for h in headers_raw:
            if isinstance(h, dict) and str(h.get("name") or "").strip():
                headers.append({"name": str(h["name"]).strip(), "value": str(h.get("value") or "")})
    return {
        "url": str(raw.get("url") or "").strip(),
        "request_method": str(raw.get("request_method") or "GET").upper(),
        "status_codes": str(raw.get("status_codes") or "200").strip(),
        "timeout": str(raw.get("timeout") or "").strip(),
        "headers": headers,
        "posts": str(raw.get("posts") or ""),
        "retrieve_mode": str(raw.get("retrieve_mode") or "BODY").upper(),
    }


def _normalize_item(raw: Dict[str, Any], *, is_prototype: bool = False) -> Dict[str, Any]:
    _require(isinstance(raw, dict), "Item inválido", field="items")
    item = deepcopy(raw)
    raw_id = item.get("uuid") or item.get("id")
    item_uuid = zabbix_uuid(raw_id) if raw_id else zabbix_uuid()
    item["id"] = item_uuid
    item["uuid"] = item_uuid

    item["name"] = _validate_name(item.get("name"), "Nome do item", "items.name")
    key = str(item.get("key_") or item.get("key") or "").strip()
    ok, err = validate_zabbix_key(key)
    _require(ok, err, field="items.key_")
    item["key_"] = key
    item.pop("key", None)

    item_type = str(item.get("type") or "Zabbix agent").strip()
    _require(item_type in ITEM_TYPES, f"Tipo de item inválido: {item_type}", field="items.type")
    item["type"] = item_type

    value_type = str(item.get("value_type") or "unsigned").strip().lower()
    _require(value_type in VALUE_TYPES, f"value_type inválido: {value_type}", field="items.value_type")
    item["value_type"] = value_type

    # Keep data_type optional for legacy callers, normalized silently
    item["data_type"] = str(item.get("data_type") or "decimal").strip().lower()

    allow_zero = item_type in {"Dependent item", "SNMP trap", "Zabbix trapper"}
    default_interval = "0" if allow_zero else "1m"
    interval_raw = item.get("interval") if item.get("interval") not in (None, "") else item.get("delay")
    interval = str(interval_raw if interval_raw not in (None, "") else default_interval).strip()
    ok, err = validate_interval(interval, allow_zero=allow_zero)
    _require(ok, err, field="items.interval")
    item["interval"] = interval
    item.pop("delay", None)

    history = str(item.get("history") or "30d").strip()
    ok, err = validate_storage_period(history)
    _require(ok, err, field="items.history")
    item["history"] = history

    trends = str(item.get("trends") if item.get("trends") not in (None, "") else ("0" if value_type in {"character", "log", "text"} else "365d")).strip()
    ok, err = validate_storage_period(trends)
    _require(ok, err, field="items.trends")
    item["trends"] = trends

    item["units"] = str(item.get("units") or "").strip()
    item["description"] = str(item.get("description") or "")
    item["enabled"] = bool(item.get("enabled", True))
    item["tags"] = _normalize_tags(item.get("tags"))
    item["preprocessing"] = _normalize_preprocessing(item.get("preprocessing"))
    item["master_item_key"] = str(item.get("master_item_key") or "").strip()
    item["snmp_oid"] = str(item.get("snmp_oid") or "").strip()
    item["params"] = str(item.get("params") or "")
    item["timeout"] = str(item.get("timeout") or "").strip()
    item["http"] = _normalize_http(item.get("http")) if item_type == "HTTP agent" or item.get("http") else {}
    if is_prototype:
        item["discover"] = bool(item.get("discover", True))
    return item


def _normalize_trigger(raw: Dict[str, Any], *, is_prototype: bool = False) -> Dict[str, Any]:
    _require(isinstance(raw, dict), "Trigger inválida", field="triggers")
    trigger = deepcopy(raw)
    raw_id = trigger.get("uuid") or trigger.get("id")
    trig_uuid = zabbix_uuid(raw_id) if raw_id else zabbix_uuid()
    trigger["id"] = trig_uuid
    trigger["uuid"] = trig_uuid

    trigger["name"] = _validate_name(trigger.get("name"), "Nome da trigger", "triggers.name")
    priority = str(trigger.get("priority") or "warning").strip().lower()
    if priority == "info":
        priority = "information"
    _require(priority in TRIGGER_PRIORITIES, f"Prioridade inválida: {priority}", field="triggers.priority")
    trigger["priority"] = priority

    expression = str(trigger.get("expression") or "").strip()
    _require(bool(expression), "Expressão da trigger é obrigatória", field="triggers.expression")
    trigger["expression"] = expression

    recovery_mode = str(trigger.get("recovery_mode") or "expression").strip().lower()
    _require(
        recovery_mode in RECOVERY_MODES,
        f"recovery_mode inválido: {recovery_mode}",
        field="triggers.recovery_mode",
    )
    trigger["recovery_mode"] = recovery_mode
    trigger["recovery_expression"] = str(trigger.get("recovery_expression") or "").strip()
    if recovery_mode == "recovery_expression":
        _require(
            bool(trigger["recovery_expression"]),
            "Expressão de recuperação (histerese) é obrigatória quando recovery_mode = recovery_expression",
            field="triggers.recovery_expression",
        )

    trigger["opdata"] = str(trigger.get("opdata") or "").strip()
    trigger["description"] = str(trigger.get("description") or "")
    trigger["manual_close"] = bool(trigger.get("manual_close", False))
    trigger["enabled"] = bool(trigger.get("enabled", True))
    trigger["tags"] = _normalize_tags(trigger.get("tags"))
    deps = trigger.get("dependencies") or []
    _require(isinstance(deps, list), "dependencies deve ser uma lista", field="triggers.dependencies")
    trigger["dependencies"] = [
        {"name": str(d.get("name") or "").strip(), "expression": str(d.get("expression") or "").strip()}
        for d in deps
        if isinstance(d, dict) and str(d.get("name") or "").strip()
    ]
    builder_meta = trigger.get("builder_meta")
    trigger["builder_meta"] = deepcopy(builder_meta) if isinstance(builder_meta, dict) else None
    if is_prototype:
        trigger["discover"] = bool(trigger.get("discover", True))
    return trigger


def _normalize_macro(raw: Dict[str, Any]) -> Dict[str, Any]:
    _require(isinstance(raw, dict), "Macro inválida", field="macros")
    macro = deepcopy(raw)
    raw_id = macro.get("id")
    macro["id"] = str(raw_id) if raw_id else f"macro-{zabbix_uuid()[:12]}"
    name = str(macro.get("macro") or "").strip()
    ok, err = validate_macro_name(name)
    _require(ok, err, field="macros.macro")
    macro["macro"] = name
    macro["value"] = str(macro.get("value") if macro.get("value") is not None else "")
    mtype = str(macro.get("type") or "text").strip().lower()
    if mtype == "secret_text":
        mtype = "secret"
    _require(mtype in MACRO_TYPES, f"Tipo de macro inválido: {mtype}", field="macros.type")
    macro["type"] = mtype
    macro["description"] = str(macro.get("description") or "")
    return macro


def _normalize_discovery_rule(raw: Dict[str, Any]) -> Dict[str, Any]:
    _require(isinstance(raw, dict), "Regra LLD inválida", field="discovery_rules")
    rule = deepcopy(raw)
    raw_id = rule.get("uuid") or rule.get("id")
    rule_uuid = zabbix_uuid(raw_id) if raw_id else zabbix_uuid()
    rule["id"] = rule_uuid
    rule["uuid"] = rule_uuid

    rule["name"] = _validate_name(rule.get("name"), "Nome da regra LLD", "discovery_rules.name")
    key = str(rule.get("key_") or rule.get("key") or "").strip()
    ok, err = validate_zabbix_key(key)
    _require(ok, err, field="discovery_rules.key_")
    rule["key_"] = key
    rule.pop("key", None)

    rtype = str(rule.get("type") or "Zabbix agent").strip()
    _require(rtype in ITEM_TYPES, f"Tipo de regra LLD inválido: {rtype}", field="discovery_rules.type")
    rule["type"] = rtype

    allow_zero = rtype in {"Dependent item", "SNMP trap", "Zabbix trapper"}
    interval_raw = rule.get("interval") if rule.get("interval") not in (None, "") else rule.get("delay")
    interval = str(interval_raw if interval_raw not in (None, "") else ("0" if allow_zero else "1h")).strip()
    ok, err = validate_interval(interval, allow_zero=allow_zero)
    _require(ok, err, field="discovery_rules.interval")
    rule["interval"] = interval
    rule.pop("delay", None)

    lifetime = str(rule.get("lifetime") or "30d").strip()
    ok, err = validate_storage_period(lifetime)
    _require(ok, err, field="discovery_rules.lifetime")
    rule["lifetime"] = lifetime
    rule["enabled_lifetime"] = str(rule.get("enabled_lifetime") or "").strip()
    rule["description"] = str(rule.get("description") or "")
    rule["enabled"] = bool(rule.get("enabled", True))
    rule["master_item_key"] = str(rule.get("master_item_key") or "").strip()
    rule["snmp_oid"] = str(rule.get("snmp_oid") or "").strip()
    rule["preprocessing"] = _normalize_preprocessing(rule.get("preprocessing"))

    # Filter conditions
    raw_filter = rule.get("filter") or {}
    evaltype = str(raw_filter.get("evaltype") or "AND_OR").strip().upper()
    if evaltype not in FILTER_EVALTYPES:
        evaltype = "AND_OR"
    conditions: List[Dict[str, str]] = []
    for idx, cond in enumerate(raw_filter.get("conditions") or []):
        if isinstance(cond, dict) and str(cond.get("macro") or "").strip():
            op = str(cond.get("operator") or "MATCHES_REGEX").strip().upper()
            if op not in FILTER_OPERATORS:
                op = "MATCHES_REGEX"
            conditions.append(
                {
                    "macro": str(cond["macro"]).strip(),
                    "value": str(cond.get("value") or ""),
                    "operator": op,
                    "formulaid": str(cond.get("formulaid") or chr(65 + (idx % 26))),
                }
            )
    rule["filter"] = {"evaltype": evaltype, "formula": str(raw_filter.get("formula") or ""), "conditions": conditions}

    item_protos = [_normalize_item(ip, is_prototype=True) for ip in (rule.get("item_prototypes") or [])]
    proto_keys = [ip["key_"] for ip in item_protos]
    _require(len(proto_keys) == len(set(proto_keys)), "Existem protótipos de item com chave duplicada na regra LLD", field="discovery_rules.item_prototypes")
    rule["item_prototypes"] = item_protos
    rule["trigger_prototypes"] = [_normalize_trigger(tp, is_prototype=True) for tp in (rule.get("trigger_prototypes") or [])]
    return rule


def _normalize_flow_layout(raw: Any) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        return {"nodes": {}, "edges": [], "viewport": {"x": 0, "y": 0, "zoom": 1}}
    nodes = raw.get("nodes") if isinstance(raw.get("nodes"), dict) else {}
    edges = raw.get("edges") if isinstance(raw.get("edges"), list) else []
    viewport = raw.get("viewport") if isinstance(raw.get("viewport"), dict) else {"x": 0, "y": 0, "zoom": 1}
    return {"nodes": deepcopy(nodes), "edges": deepcopy(edges), "viewport": deepcopy(viewport)}


def normalize_template(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Validate and normalize a template into the canonical IR (schema_version=1)."""
    _require(isinstance(raw, dict), "Template deve ser um objeto JSON")
    result = deepcopy(raw)

    result["schema_version"] = SCHEMA_VERSION
    raw_id = result.get("uuid") or result.get("id")
    tpl_uuid = zabbix_uuid(raw_id) if raw_id else zabbix_uuid()
    result["id"] = tpl_uuid
    result["uuid"] = tpl_uuid

    name = _validate_name(result.get("name"), "Nome do template", "name")
    result["name"] = name
    technical_name = str(result.get("template") or name).strip()
    result["template"] = _validate_name(technical_name, "Nome técnico do template", "template")
    result["description"] = str(result.get("description") or "")

    version = str(result.get("version") or "7.0").strip()
    _require(
        version in SUPPORTED_VERSIONS,
        f"Versão Zabbix não suportada: {version}. Use 6.0, 6.4 ou 7.0",
        field="version",
    )
    result["version"] = version
    result["updated_at"] = utc_now_iso()

    raw_groups = result.get("groups")
    if raw_groups is None:
        raw_groups = []
    _require(isinstance(raw_groups, list), "groups deve ser uma lista", field="groups")
    groups: List[str] = []
    for g in raw_groups:
        gname = g.get("name") if isinstance(g, dict) else g
        gtext = str(gname or "").strip()
        if gtext and gtext not in groups:
            groups.append(gtext)
    result["groups"] = groups or ["Templates/Custom"]

    result["tags"] = _normalize_tags(result.get("tags"))

    raw_items = result.get("items") or []
    _require(isinstance(raw_items, list), "items deve ser uma lista", field="items")
    items = [_normalize_item(i) for i in raw_items]
    keys = [i["key_"] for i in items]
    _require(len(keys) == len(set(keys)), "Existem items com key_ duplicada", field="items")
    result["items"] = items

    raw_triggers = result.get("triggers") or []
    _require(isinstance(raw_triggers, list), "triggers deve ser uma lista", field="triggers")
    result["triggers"] = [_normalize_trigger(t) for t in raw_triggers]

    raw_macros = result.get("macros") or []
    _require(isinstance(raw_macros, list), "macros deve ser uma lista", field="macros")
    macros = [_normalize_macro(m) for m in raw_macros]
    macro_names = [m["macro"] for m in macros]
    _require(len(macro_names) == len(set(macro_names)), "Existem macros duplicadas", field="macros")
    result["macros"] = macros

    raw_lld = result.get("discovery_rules") or []
    _require(isinstance(raw_lld, list), "discovery_rules deve ser uma lista", field="discovery_rules")
    lld_rules = [_normalize_discovery_rule(r) for r in raw_lld]
    lld_keys = [r["key_"] for r in lld_rules]
    _require(len(lld_keys) == len(set(lld_keys)), "Existem regras LLD com chave duplicada", field="discovery_rules")
    result["discovery_rules"] = lld_rules

    result["flow_layout"] = _normalize_flow_layout(result.get("flow_layout"))
    return result
