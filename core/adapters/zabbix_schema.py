"""Official Zabbix 6.0 / 6.4 / 7.0 schema mapping (IR <-> zabbix_export dict).

Key multi-version differences handled here:
- 6.0 LTS uses top-level `groups` (with uuid + name); 6.4 and 7.0 use `template_groups`.
- All exported UUIDs are 32-char lowercase hex strings without hyphens.
- Item types, value types and trigger priorities use official Zabbix 6.0+ textual enums.
- Single-item triggers are nested under `item.triggers`; multi-item or unmatched triggers
  are placed under top-level `zabbix_export.triggers` (official Zabbix 6.0+ format).
- `/TEMPLATE/` and `/HOST/` placeholders in trigger expressions are resolved automatically
  to the template's technical name upon export.
- Version-specific fields (`timeout` on items, `enabled_lifetime` on LLD, `BROWSER` type)
  are emitted only for Zabbix 7.0+.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from ..ir import SUPPORTED_VERSIONS, TemplateBuilderError, normalize_template, zabbix_uuid
from ..validator import extract_expression_item_refs

_ITEM_TYPE_TO_ZBX = {
    "Zabbix agent": "ZABBIX_PASSIVE",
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
    "Zabbix trapper": "TRAP",
    "Zabbix internal": "INTERNAL",
    "Browser": "BROWSER",
}

_ZBX_TO_ITEM_TYPE = {v: k for k, v in _ITEM_TYPE_TO_ZBX.items()}
_ZBX_TO_ITEM_TYPE.update(
    {
        "ZABBIX": "Zabbix agent",
        "0": "Zabbix agent",
        "2": "Zabbix trapper",
        "3": "Simple check",
        "5": "Zabbix internal",
        "7": "Zabbix agent (active)",
        "10": "External check",
        "11": "ODBC",
        "12": "IPMI agent",
        "13": "SSH agent",
        "14": "TELNET agent",
        "15": "Calculated",
        "16": "JMX agent",
        "17": "SNMP trap",
        "18": "Dependent item",
        "19": "HTTP agent",
        "20": "SNMP agent",
        "21": "Script",
        "22": "Browser",
    }
)

_VALUE_TYPE_TO_ZBX = {
    "float": "FLOAT",
    "character": "CHAR",
    "log": "LOG",
    "unsigned": "UNSIGNED",
    "text": "TEXT",
}

_ZBX_TO_VALUE_TYPE = {
    "FLOAT": "float",
    "CHAR": "character",
    "LOG": "log",
    "UNSIGNED": "unsigned",
    "TEXT": "text",
    "0": "float",
    "1": "character",
    "2": "log",
    "3": "unsigned",
    "4": "text",
}

_PRIORITY_TO_ZBX = {
    "not classified": "NOT_CLASSIFIED",
    "information": "INFO",
    "warning": "WARNING",
    "average": "AVERAGE",
    "high": "HIGH",
    "disaster": "DISASTER",
}

_ZBX_TO_PRIORITY = {
    "NOT_CLASSIFIED": "not classified",
    "INFO": "information",
    "INFORMATION": "information",
    "WARNING": "warning",
    "AVERAGE": "average",
    "HIGH": "high",
    "DISASTER": "disaster",
    "0": "not classified",
    "1": "information",
    "2": "warning",
    "3": "average",
    "4": "high",
    "5": "disaster",
}

_RECOVERY_MODE_TO_ZBX = {
    "expression": "EXPRESSION",
    "recovery_expression": "RECOVERY_EXPRESSION",
    "none": "NONE",
}

_ZBX_TO_RECOVERY_MODE = {
    "EXPRESSION": "expression",
    "RECOVERY_EXPRESSION": "recovery_expression",
    "NONE": "none",
    "0": "expression",
    "1": "recovery_expression",
    "2": "none",
}

_MACRO_TYPE_TO_ZBX = {
    "text": "TEXT",
    "secret": "SECRET_TEXT",
    "vault": "VAULT",
}

_ZBX_TO_MACRO_TYPE = {
    "TEXT": "text",
    "SECRET_TEXT": "secret",
    "VAULT": "vault",
    "0": "text",
    "1": "secret",
    "2": "vault",
}

_PLACEHOLDER_RE = re.compile(r"/(?:TEMPLATE|HOST)/")


def resolve_expression_template_name(expression: str, technical_name: str) -> str:
    """Replace /TEMPLATE/ or /HOST/ placeholders with the actual template technical name."""
    if not expression:
        return ""
    return _PLACEHOLDER_RE.sub(f"/{technical_name}/", expression)


def _export_trigger_dict(trigger: Dict[str, Any], technical_name: str, *, is_prototype: bool = False) -> Dict[str, Any]:
    data: Dict[str, Any] = {
        "uuid": zabbix_uuid(trigger.get("uuid") or trigger.get("id")),
        "expression": resolve_expression_template_name(trigger["expression"], technical_name),
        "name": trigger["name"],
    }
    if trigger.get("opdata"):
        data["opdata"] = trigger["opdata"]
    rec_mode = trigger.get("recovery_mode", "expression")
    if rec_mode != "expression":
        data["recovery_mode"] = _RECOVERY_MODE_TO_ZBX[rec_mode]
    if rec_mode == "recovery_expression" and trigger.get("recovery_expression"):
        data["recovery_expression"] = resolve_expression_template_name(
            trigger["recovery_expression"], technical_name
        )
    data["priority"] = _PRIORITY_TO_ZBX[trigger["priority"]]
    if trigger.get("description"):
        data["description"] = trigger["description"]
    if trigger.get("manual_close"):
        data["manual_close"] = "YES"
    if not trigger.get("enabled", True):
        data["status"] = "DISABLED"
    if is_prototype and not trigger.get("discover", True):
        data["discover"] = "NO_DISCOVER"
    if trigger.get("tags"):
        data["tags"] = [{"tag": t["tag"], "value": t.get("value", "")} for t in trigger["tags"]]
    if trigger.get("dependencies"):
        data["dependencies"] = [
            {
                "name": dep["name"],
                "expression": resolve_expression_template_name(dep["expression"], technical_name),
            }
            for dep in trigger["dependencies"]
        ]
    return data


def _export_preprocessing_list(steps: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    exported: List[Dict[str, Any]] = []
    for step in steps:
        entry: Dict[str, Any] = {"type": step["type"]}
        if step.get("parameters"):
            entry["parameters"] = list(step["parameters"])
        if step.get("error_handler"):
            entry["error_handler"] = step["error_handler"]
            if step.get("error_handler_params"):
                entry["error_handler_params"] = step["error_handler_params"]
        exported.append(entry)
    return exported


def _export_item_dict(
    item: Dict[str, Any],
    version: str,
    attached_triggers: Optional[List[Dict[str, Any]]] = None,
    *,
    is_prototype: bool = False,
) -> Dict[str, Any]:
    zbx_type = _ITEM_TYPE_TO_ZBX[item["type"]]
    if zbx_type == "BROWSER" and version != "7.0":
        zbx_type = "SCRIPT"

    data: Dict[str, Any] = {
        "uuid": zabbix_uuid(item.get("uuid") or item.get("id")),
        "name": item["name"],
    }
    if zbx_type != "ZABBIX_PASSIVE":
        data["type"] = zbx_type
    data["key"] = item["key_"]

    if item["type"] not in {"Dependent item", "SNMP trap", "Zabbix trapper"}:
        data["delay"] = item["interval"]
    data["history"] = item["history"]
    if item["value_type"] in {"unsigned", "float"}:
        data["trends"] = item["trends"]
    else:
        data["trends"] = "0"
    if item["value_type"] != "unsigned":
        data["value_type"] = _VALUE_TYPE_TO_ZBX[item["value_type"]]
    if item.get("units"):
        data["units"] = item["units"]
    if item.get("description"):
        data["description"] = item["description"]
    if not item.get("enabled", True):
        data["status"] = "DISABLED"
    if is_prototype and not item.get("discover", True):
        data["discover"] = "NO_DISCOVER"

    # Type-specific fields
    if item["type"] == "Dependent item" and item.get("master_item_key"):
        data["master_item"] = {"key": item["master_item_key"]}
    if item["type"] == "SNMP agent" and item.get("snmp_oid"):
        data["snmp_oid"] = item["snmp_oid"]
    if item["type"] in {"Script", "Calculated", "Database monitor", "ODBC", "SSH agent", "TELNET agent"} and item.get("params"):
        data["params"] = item["params"]
    if item["type"] == "HTTP agent" and item.get("http"):
        http = item["http"]
        if http.get("url"):
            data["url"] = http["url"]
        if http.get("request_method") and http["request_method"] != "GET":
            data["request_method"] = http["request_method"]
        if http.get("status_codes") and http["status_codes"] != "200":
            data["status_codes"] = http["status_codes"]
        if http.get("headers"):
            data["headers"] = [{"name": h["name"], "value": h["value"]} for h in http["headers"]]
        if http.get("posts"):
            data["posts"] = http["posts"]
        if http.get("retrieve_mode") and http["retrieve_mode"] != "BODY":
            data["retrieve_mode"] = http["retrieve_mode"]
        if http.get("timeout"):
            data["timeout"] = http["timeout"]

    # Zabbix 7.0 per-item timeout for non-HTTP items
    if version == "7.0" and item.get("timeout") and "timeout" not in data:
        data["timeout"] = item["timeout"]

    if item.get("preprocessing"):
        data["preprocessing"] = _export_preprocessing_list(item["preprocessing"])
    if item.get("tags"):
        data["tags"] = [{"tag": t["tag"], "value": t.get("value", "")} for t in item["tags"]]
    if attached_triggers:
        key_name = "trigger_prototypes" if is_prototype else "triggers"
        data[key_name] = attached_triggers
    return data


def _partition_triggers(
    triggers: List[Dict[str, Any]],
    items: List[Dict[str, Any]],
    technical_name: str,
) -> Tuple[Dict[str, List[Dict[str, Any]]], List[Dict[str, Any]]]:
    """Attach single-item triggers to their item; keep multi-item/orphan triggers top-level."""
    item_keys = {i["key_"] for i in items}
    by_item: Dict[str, List[Dict[str, Any]]] = {k: [] for k in item_keys}
    top_level: List[Dict[str, Any]] = []

    for trig in triggers:
        resolved_expr = resolve_expression_template_name(trig["expression"], technical_name)
        resolved_rec = resolve_expression_template_name(trig.get("recovery_expression", ""), technical_name)
        refs = extract_expression_item_refs(resolved_expr) + extract_expression_item_refs(resolved_rec)
        matched_keys = {k for (host, k) in refs if host == technical_name and k in item_keys}
        if len(matched_keys) == 1:
            only_key = next(iter(matched_keys))
            by_item[only_key].append(trig)
        else:
            top_level.append(trig)
    return by_item, top_level


def _export_discovery_rule(rule: Dict[str, Any], technical_name: str, version: str) -> Dict[str, Any]:
    zbx_type = _ITEM_TYPE_TO_ZBX[rule["type"]]
    data: Dict[str, Any] = {
        "uuid": zabbix_uuid(rule.get("uuid") or rule.get("id")),
        "name": rule["name"],
    }
    if zbx_type != "ZABBIX_PASSIVE":
        data["type"] = zbx_type
    data["key"] = rule["key_"]
    if rule["type"] not in {"Dependent item", "SNMP trap", "Zabbix trapper"}:
        data["delay"] = rule["interval"]
    data["lifetime"] = rule["lifetime"]
    if version == "7.0" and rule.get("enabled_lifetime"):
        data["enabled_lifetime"] = rule["enabled_lifetime"]
    if rule.get("description"):
        data["description"] = rule["description"]
    if not rule.get("enabled", True):
        data["status"] = "DISABLED"
    if rule["type"] == "Dependent item" and rule.get("master_item_key"):
        data["master_item"] = {"key": rule["master_item_key"]}
    if rule["type"] == "SNMP agent" and rule.get("snmp_oid"):
        data["snmp_oid"] = rule["snmp_oid"]

    flt = rule.get("filter") or {}
    conditions = flt.get("conditions") or []
    if conditions:
        filter_block: Dict[str, Any] = {}
        if flt.get("evaltype") and flt["evaltype"] != "AND_OR":
            filter_block["evaltype"] = flt["evaltype"]
        if flt.get("formula"):
            filter_block["formula"] = flt["formula"]
        filter_block["conditions"] = [
            {
                "macro": c["macro"],
                "value": c.get("value", ""),
                **({"operator": c["operator"]} if c.get("operator", "MATCHES_REGEX") != "MATCHES_REGEX" else {}),
                "formulaid": c.get("formulaid") or chr(65 + idx),
            }
            for idx, c in enumerate(conditions)
        ]
        data["filter"] = filter_block

    if rule.get("preprocessing"):
        data["preprocessing"] = _export_preprocessing_list(rule["preprocessing"])

    proto_items = rule.get("item_prototypes") or []
    proto_triggers = rule.get("trigger_prototypes") or []
    by_proto, orphan_proto_triggers = _partition_triggers(proto_triggers, proto_items, technical_name)

    if proto_items:
        data["item_prototypes"] = [
            _export_item_dict(
                ip,
                version,
                [_export_trigger_dict(tp, technical_name, is_prototype=True) for tp in by_proto.get(ip["key_"], [])],
                is_prototype=True,
            )
            for ip in proto_items
        ]
    if orphan_proto_triggers:
        data["trigger_prototypes"] = [
            _export_trigger_dict(tp, technical_name, is_prototype=True) for tp in orphan_proto_triggers
        ]
    return data


def build_zabbix_export_dict(template: Dict[str, Any], *, target_version: Optional[str] = None) -> Dict[str, Any]:
    """Convert canonical IR to official Zabbix 6.0 / 6.4 / 7.0 `zabbix_export` dictionary."""
    ir = normalize_template(template)
    version = str(target_version or ir["version"]).strip()
    if version not in SUPPORTED_VERSIONS:
        raise TemplateBuilderError(f"Versão alvo inválida: {version}. Use 6.0, 6.4 ou 7.0", field="version")

    technical_name = ir["template"]
    groups = ir["groups"]
    group_entries = [{"uuid": zabbix_uuid(f"template-group:{g}"), "name": g} for g in groups]

    by_item, top_triggers = _partition_triggers(ir["triggers"], ir["items"], technical_name)

    exported_items = [
        _export_item_dict(
            item,
            version,
            [_export_trigger_dict(t, technical_name) for t in by_item.get(item["key_"], [])],
        )
        for item in ir["items"]
    ]

    template_block: Dict[str, Any] = {
        "uuid": zabbix_uuid(ir["uuid"]),
        "template": technical_name,
        "name": ir["name"],
    }
    if ir.get("description"):
        template_block["description"] = ir["description"]
    template_block["groups"] = [{"name": g} for g in groups]
    if exported_items:
        template_block["items"] = exported_items
    if ir.get("discovery_rules"):
        template_block["discovery_rules"] = [
            _export_discovery_rule(r, technical_name, version) for r in ir["discovery_rules"]
        ]
    if ir.get("tags"):
        template_block["tags"] = [{"tag": t["tag"], "value": t.get("value", "")} for t in ir["tags"]]
    if ir.get("macros"):
        macros_out: List[Dict[str, Any]] = []
        for m in ir["macros"]:
            entry: Dict[str, Any] = {"macro": m["macro"]}
            mtype = m.get("type", "text")
            if mtype != "text":
                entry["type"] = _MACRO_TYPE_TO_ZBX[mtype]
            if mtype != "secret":
                entry["value"] = m.get("value", "")
            if m.get("description"):
                entry["description"] = m["description"]
            macros_out.append(entry)
        template_block["macros"] = macros_out

    export_root: Dict[str, Any] = {
        "version": version,
    }
    if version == "6.0":
        export_root["date"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        export_root["groups"] = group_entries
    else:
        export_root["template_groups"] = group_entries

    export_root["templates"] = [template_block]

    if top_triggers:
        export_root["triggers"] = [_export_trigger_dict(t, technical_name) for t in top_triggers]

    return {"zabbix_export": export_root}


def _as_list(val: Any) -> List[Any]:
    if val is None:
        return []
    if isinstance(val, list):
        return val
    return [val]


def _parse_item_dict(raw: Dict[str, Any], *, is_prototype: bool = False) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    raw_type = str(raw.get("type") or "ZABBIX_PASSIVE").strip().upper()
    item_type = _ZBX_TO_ITEM_TYPE.get(raw_type, "Zabbix agent")
    raw_vtype = str(raw.get("value_type") or "UNSIGNED").strip().upper()
    value_type = _ZBX_TO_VALUE_TYPE.get(raw_vtype, "unsigned")

    http: Dict[str, Any] = {}
    if item_type == "HTTP agent" or raw.get("url"):
        http = {
            "url": str(raw.get("url") or ""),
            "request_method": str(raw.get("request_method") or "GET").upper(),
            "status_codes": str(raw.get("status_codes") or "200"),
            "timeout": str(raw.get("timeout") or ""),
            "headers": [
                {"name": str(h.get("name") or ""), "value": str(h.get("value") or "")}
                for h in _as_list(raw.get("headers"))
                if isinstance(h, dict) and h.get("name")
            ],
            "posts": str(raw.get("posts") or ""),
            "retrieve_mode": str(raw.get("retrieve_mode") or "BODY").upper(),
        }

    master = raw.get("master_item")
    master_key = master.get("key", "") if isinstance(master, dict) else ""

    status = str(raw.get("status") or "ENABLED").strip().upper()
    enabled = status not in {"DISABLED", "1"}

    item_ir: Dict[str, Any] = {
        "uuid": raw.get("uuid") or zabbix_uuid(),
        "name": str(raw.get("name") or raw.get("key") or "Item sem nome"),
        "key_": str(raw.get("key") or raw.get("key_") or ""),
        "type": item_type,
        "value_type": value_type,
        "interval": str(raw.get("delay") if raw.get("delay") not in (None, "") else ("0" if item_type in {"Dependent item", "SNMP trap", "Zabbix trapper"} else "1m")),
        "history": str(raw.get("history") or "30d"),
        "trends": str(raw.get("trends") if raw.get("trends") not in (None, "") else ("0" if value_type in {"character", "log", "text"} else "365d")),
        "units": str(raw.get("units") or ""),
        "description": str(raw.get("description") or ""),
        "enabled": enabled,
        "tags": _as_list(raw.get("tags")),
        "preprocessing": [
            {
                "type": str(p.get("type") or "").upper(),
                "parameters": [str(x) for x in _as_list(p.get("parameters"))],
                **({"error_handler": str(p["error_handler"]).upper()} if p.get("error_handler") else {}),
                **({"error_handler_params": str(p["error_handler_params"])} if p.get("error_handler_params") else {}),
            }
            for p in _as_list(raw.get("preprocessing"))
            if isinstance(p, dict) and p.get("type")
        ],
        "master_item_key": str(master_key),
        "snmp_oid": str(raw.get("snmp_oid") or ""),
        "params": str(raw.get("params") or ""),
        "timeout": str(raw.get("timeout") or ""),
        "http": http,
    }
    if is_prototype:
        item_ir["discover"] = str(raw.get("discover") or "DISCOVER").upper() != "NO_DISCOVER"

    nested_key = "trigger_prototypes" if is_prototype else "triggers"
    nested_triggers = [_parse_trigger_dict(t, is_prototype=is_prototype) for t in _as_list(raw.get(nested_key)) if isinstance(t, dict)]
    return item_ir, nested_triggers


def _parse_trigger_dict(raw: Dict[str, Any], *, is_prototype: bool = False) -> Dict[str, Any]:
    raw_prio = str(raw.get("priority") or "WARNING").strip().upper()
    priority = _ZBX_TO_PRIORITY.get(raw_prio, "warning")
    raw_rec = str(raw.get("recovery_mode") or "EXPRESSION").strip().upper()
    recovery_mode = _ZBX_TO_RECOVERY_MODE.get(raw_rec, "expression")
    status = str(raw.get("status") or "ENABLED").strip().upper()
    manual_close = str(raw.get("manual_close") or "NO").strip().upper() in {"YES", "1", "TRUE"}

    trig: Dict[str, Any] = {
        "uuid": raw.get("uuid") or zabbix_uuid(),
        "name": str(raw.get("name") or "Trigger importada"),
        "expression": str(raw.get("expression") or ""),
        "priority": priority,
        "recovery_mode": recovery_mode,
        "recovery_expression": str(raw.get("recovery_expression") or ""),
        "opdata": str(raw.get("opdata") or ""),
        "description": str(raw.get("description") or ""),
        "manual_close": manual_close,
        "enabled": status not in {"DISABLED", "1"},
        "tags": _as_list(raw.get("tags")),
        "dependencies": [
            {"name": str(d.get("name") or ""), "expression": str(d.get("expression") or "")}
            for d in _as_list(raw.get("dependencies"))
            if isinstance(d, dict) and d.get("name")
        ],
    }
    if is_prototype:
        trig["discover"] = str(raw.get("discover") or "DISCOVER").upper() != "NO_DISCOVER"
    return trig


def parse_zabbix_export_dict(data: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
    """Parse an official Zabbix YAML/XML dictionary into canonical IR + import warnings."""
    if not isinstance(data, dict) or "zabbix_export" not in data:
        raise TemplateBuilderError("Documento não contém a raiz 'zabbix_export'", code="invalid_import")

    root = data["zabbix_export"]
    if not isinstance(root, dict):
        raise TemplateBuilderError("Estrutura 'zabbix_export' inválida", code="invalid_import")

    warnings: List[str] = []
    raw_version = str(root.get("version") or "7.0").strip()
    if raw_version not in SUPPORTED_VERSIONS:
        warnings.append(f"Versão de origem '{raw_version}' normalizada para '7.0'.")
        version = "7.0"
    else:
        version = raw_version

    templates = _as_list(root.get("templates"))
    if not templates or not isinstance(templates[0], dict):
        raise TemplateBuilderError("Nenhum template encontrado em 'zabbix_export.templates'", code="invalid_import")
    if len(templates) > 1:
        warnings.append(f"O arquivo contém {len(templates)} templates; importando o primeiro ('{templates[0].get('name') or templates[0].get('template')}').")

    tpl = templates[0]
    tpl_groups = [
        g.get("name") if isinstance(g, dict) else str(g)
        for g in _as_list(tpl.get("groups"))
        if (g.get("name") if isinstance(g, dict) else str(g))
    ]
    if not tpl_groups:
        top_groups = root.get("template_groups") or root.get("groups") or []
        tpl_groups = [g.get("name") for g in _as_list(top_groups) if isinstance(g, dict) and g.get("name")]

    items_ir: List[Dict[str, Any]] = []
    triggers_ir: List[Dict[str, Any]] = []

    for raw_item in _as_list(tpl.get("items")):
        if not isinstance(raw_item, dict):
            continue
        item_ir, nested_trigs = _parse_item_dict(raw_item)
        items_ir.append(item_ir)
        triggers_ir.extend(nested_trigs)

    # Support both official top-level `zabbix_export.triggers` and legacy `template.triggers`
    for raw_trig in _as_list(tpl.get("triggers")) + _as_list(root.get("triggers")):
        if isinstance(raw_trig, dict):
            triggers_ir.append(_parse_trigger_dict(raw_trig))

    macros_ir: List[Dict[str, Any]] = []
    for raw_macro in _as_list(tpl.get("macros")):
        if not isinstance(raw_macro, dict) or not raw_macro.get("macro"):
            continue
        mtype = _ZBX_TO_MACRO_TYPE.get(str(raw_macro.get("type") or "TEXT").upper(), "text")
        macros_ir.append(
            {
                "macro": str(raw_macro["macro"]),
                "value": str(raw_macro.get("value") if raw_macro.get("value") is not None else ""),
                "type": mtype,
                "description": str(raw_macro.get("description") or ""),
            }
        )

    lld_ir: List[Dict[str, Any]] = []
    for raw_rule in _as_list(tpl.get("discovery_rules")):
        if not isinstance(raw_rule, dict):
            continue
        raw_type = str(raw_rule.get("type") or "ZABBIX_PASSIVE").strip().upper()
        rtype = _ZBX_TO_ITEM_TYPE.get(raw_type, "Zabbix agent")
        master = raw_rule.get("master_item")
        master_key = master.get("key", "") if isinstance(master, dict) else ""
        proto_items: List[Dict[str, Any]] = []
        proto_triggers: List[Dict[str, Any]] = []
        for raw_ip in _as_list(raw_rule.get("item_prototypes")):
            if isinstance(raw_ip, dict):
                ip_ir, nested_tp = _parse_item_dict(raw_ip, is_prototype=True)
                proto_items.append(ip_ir)
                proto_triggers.extend(nested_tp)
        for raw_tp in _as_list(raw_rule.get("trigger_prototypes")):
            if isinstance(raw_tp, dict):
                proto_triggers.append(_parse_trigger_dict(raw_tp, is_prototype=True))

        flt = raw_rule.get("filter") if isinstance(raw_rule.get("filter"), dict) else {}
        lld_ir.append(
            {
                "uuid": raw_rule.get("uuid") or zabbix_uuid(),
                "name": str(raw_rule.get("name") or raw_rule.get("key") or "LLD"),
                "key_": str(raw_rule.get("key") or ""),
                "type": rtype,
                "interval": str(raw_rule.get("delay") or ("0" if rtype == "Dependent item" else "1h")),
                "lifetime": str(raw_rule.get("lifetime") or "30d"),
                "enabled_lifetime": str(raw_rule.get("enabled_lifetime") or ""),
                "description": str(raw_rule.get("description") or ""),
                "enabled": str(raw_rule.get("status") or "ENABLED").upper() not in {"DISABLED", "1"},
                "master_item_key": str(master_key),
                "snmp_oid": str(raw_rule.get("snmp_oid") or ""),
                "preprocessing": _as_list(raw_rule.get("preprocessing")),
                "filter": {
                    "evaltype": str(flt.get("evaltype") or "AND_OR").upper(),
                    "formula": str(flt.get("formula") or ""),
                    "conditions": _as_list(flt.get("conditions")),
                },
                "item_prototypes": proto_items,
                "trigger_prototypes": proto_triggers,
            }
        )

    ir = normalize_template(
        {
            "uuid": tpl.get("uuid") or zabbix_uuid(),
            "template": str(tpl.get("template") or tpl.get("name") or "Imported Template"),
            "name": str(tpl.get("name") or tpl.get("template") or "Imported Template"),
            "description": str(tpl.get("description") or ""),
            "version": version,
            "groups": tpl_groups or ["Templates/Imported"],
            "tags": _as_list(tpl.get("tags")),
            "items": items_ir,
            "triggers": triggers_ir,
            "macros": macros_ir,
            "discovery_rules": lld_ir,
        }
    )
    return ir, warnings
