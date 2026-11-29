"""Anti-fatigue and Zabbix best-practices linter + 1-click Quick Fixes."""

from __future__ import annotations

import re
from copy import deepcopy
from typing import Any, Dict, List, Optional

from .adapters.zabbix_schema import resolve_expression_template_name
from .ir import TemplateBuilderError, normalize_template, zabbix_uuid
from .validator import contains_lld_macro, extract_expression_item_refs

_SHORT_WINDOW_RE = re.compile(r",\s*(\d+)([sm])\s*([,)])")
_HARDCODED_THRESHOLD_RE = re.compile(r"([<>]=?)\s*(\d+(?:\.\d+)?)\s*($|\)|and|or)", re.IGNORECASE)
_VOLATILE_HINTS = ("cpu", "disk", "iowait", "io", "mem", "memory", "net.if", "traffic", "load")


def lint_template(template: Dict[str, Any]) -> Dict[str, Any]:
    """Audit a template for Zabbix import errors, version compatibility and alert fatigue risks."""
    ir = normalize_template(template)
    version = ir["version"]
    technical_name = ir["template"]
    item_keys = {i["key_"] for i in ir["items"]}
    macro_names = {m["macro"] for m in ir["macros"]}

    findings: List[Dict[str, Any]] = []

    def add(
        severity: str,
        code: str,
        message: str,
        *,
        entity_type: str = "template",
        entity_id: str = "",
        suggestion: str = "",
        doc_topic: str = "",
        quick_fix: Optional[Dict[str, Any]] = None,
    ) -> None:
        entry: Dict[str, Any] = {
            "severity": severity,
            "code": code,
            "message": message,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "suggestion": suggestion,
            "doc_topic": doc_topic,
        }
        if quick_fix:
            entry["quick_fix"] = quick_fix
        findings.append(entry)

    # Item checks
    for item in ir["items"]:
        iid = item["id"]
        if item["type"] == "Dependent item":
            if not item.get("master_item_key"):
                add("error", "dependent_missing_master", f"Item dependente '{item['name']}' não define item master.", entity_type="item", entity_id=iid, suggestion="Selecione um item master existente no template.", doc_topic="http_agent")
            elif item["master_item_key"] not in item_keys:
                add("error", "dependent_invalid_master", f"Item dependente '{item['name']}' referencia master inexistente: '{item['master_item_key']}'.", entity_type="item", entity_id=iid, doc_topic="http_agent")

        if item["type"] == "SNMP agent" and not item.get("snmp_oid"):
            add("error", "snmp_missing_oid", f"Item SNMP '{item['name']}' está sem OID configurada.", entity_type="item", entity_id=iid, suggestion="Informe o OID SNMP (ex.: 1.3.6.1.2.1.1.3.0).", doc_topic="snmp_agent")

        if item["type"] == "SNMP agent" and version == "6.0" and item.get("snmp_oid", "").startswith("walk["):
            add("warning", "version_snmp_walk", f"Item '{item['name']}' usa walk[...] que só é suportado a partir do Zabbix 6.4.", entity_type="item", entity_id=iid, suggestion="Altere a versão alvo para 6.4/7.0 ou use OID individual no 6.0.", doc_topic="snmp_agent")

        if item["type"] == "HTTP agent" and not item.get("http", {}).get("url"):
            add("error", "http_missing_url", f"Item HTTP '{item['name']}' está sem URL configurada.", entity_type="item", entity_id=iid, doc_topic="http_agent")

        if item["type"] == "Browser" and version != "7.0":
            add("warning", "version_browser_item", f"Item '{item['name']}' usa tipo Browser (exclusivo Zabbix 7.0).", entity_type="item", entity_id=iid)

        if item.get("timeout") and item["type"] != "HTTP agent" and version != "7.0":
            add("warning", "version_item_timeout", f"Timeout por item em '{item['name']}' só é exportado no Zabbix 7.0.", entity_type="item", entity_id=iid)

        if contains_lld_macro(item["key_"]):
            add("error", "lld_macro_in_regular_item", f"Item comum '{item['name']}' contém macro LLD ({{#...}}). Mova para uma Regra LLD.", entity_type="item", entity_id=iid, doc_topic="lld_overview")

        if not item.get("description"):
            add("info", "item_missing_description", f"Item '{item['name']}' está sem descrição operacional.", entity_type="item", entity_id=iid)

    # Trigger checks
    for trig in ir["triggers"]:
        tid = trig["id"]
        expr = resolve_expression_template_name(trig["expression"], technical_name)
        refs = extract_expression_item_refs(expr)
        for host, key in refs:
            if host == technical_name and key not in item_keys:
                add("error", "trigger_unknown_item", f"Trigger '{trig['name']}' referencia chave inexistente no template: '{key}'.", entity_type="trigger", entity_id=tid, suggestion="Crie o item correspondente ou corrija a chave na expressão.")

        lower_ctx = f"{trig['name']} {expr}".lower()
        is_volatile = any(hint in lower_ctx for hint in _VOLATILE_HINTS)

        if is_volatile and "last(" in expr:
            add(
                "warning",
                "volatile_last_function",
                f"Trigger '{trig['name']}' usa last() em métrica volátil — alto risco de falsos positivos em picos curtos.",
                entity_type="trigger",
                entity_id=tid,
                suggestion="Troque last() por min(..., {$DURACAO}) ou percentile(..., 95).",
                doc_topic="sustained_duration",
                quick_fix={"code": "volatile_last_function", "entity_id": tid, "label": "Converter para min(..., 30m)"},
            )

        if is_volatile:
            short_match = _SHORT_WINDOW_RE.search(expr)
            if short_match:
                val, unit = int(short_match.group(1)), short_match.group(2)
                seconds = val if unit == "s" else val * 60
                if seconds < 900:
                    add(
                        "warning",
                        "short_sustained_window",
                        f"Trigger '{trig['name']}' avalia janela curta ({val}{unit}) em recurso de workload (CPU/I/O/Memória).",
                        entity_type="trigger",
                        entity_id=tid,
                        suggestion="Use janela >= 30m parametrizada por macro para ignorar picos legítimos.",
                        doc_topic="sustained_duration",
                        quick_fix={"code": "short_sustained_window", "entity_id": tid, "label": "Usar macro {$...DURATION} = 30m"},
                    )

        if trig["recovery_mode"] == "expression" and is_volatile:
            add(
                "warning",
                "missing_hysteresis",
                f"Trigger '{trig['name']}' não possui expressão de recuperação (histerese), podendo gerar abre/fecha (flapping).",
                entity_type="trigger",
                entity_id=tid,
                suggestion="Ative recovery_mode='recovery_expression' com folga de 10–15%.",
                doc_topic="hysteresis",
                quick_fix={"code": "missing_hysteresis", "entity_id": tid, "label": "Adicionar histerese automática"},
            )

        if _HARDCODED_THRESHOLD_RE.search(expr) and "{$" not in expr:
            add(
                "info",
                "hardcoded_threshold",
                f"Trigger '{trig['name']}' usa limiar numérico fixo em vez de Macro.",
                entity_type="trigger",
                entity_id=tid,
                suggestion="Extraia o valor para uma macro {$...} para permitir ajuste por host no Zabbix.",
                doc_topic="user_macros",
                quick_fix={"code": "hardcoded_threshold", "entity_id": tid, "label": "Extrair limiar para Macro {$...}"},
            )

        for used_macro in sorted(set(re.findall(r"\{\$[A-Z0-9_.]+\}", expr))):
            if used_macro not in macro_names:
                add(
                    "warning",
                    "undefined_macro",
                    f"Trigger '{trig['name']}' usa a macro {used_macro}, que não está declarada no template.",
                    entity_type="trigger",
                    entity_id=tid,
                    suggestion=f"Adicione a macro {used_macro} com um valor padrão seguro.",
                    doc_topic="user_macros",
                    quick_fix={"code": "undefined_macro", "entity_id": tid, "param": used_macro, "label": f"Criar macro {used_macro}"},
                )

    for rule in ir["discovery_rules"]:
        rid = rule["id"]
        if rule.get("enabled_lifetime") and version != "7.0":
            add("warning", "version_lld_enabled_lifetime", f"Regra LLD '{rule['name']}' usa enabled_lifetime (suportado apenas no Zabbix 7.0).", entity_type="discovery_rule", entity_id=rid, doc_topic="lld_overview")
        if not rule.get("item_prototypes"):
            add("info", "lld_without_prototypes", f"Regra LLD '{rule['name']}' ainda não possui protótipos de item.", entity_type="discovery_rule", entity_id=rid, doc_topic="lld_overview")

    counts = {
        "error": sum(1 for f in findings if f["severity"] == "error"),
        "warning": sum(1 for f in findings if f["severity"] == "warning"),
        "info": sum(1 for f in findings if f["severity"] == "info"),
    }
    score = max(0, 100 - counts["error"] * 25 - counts["warning"] * 10 - counts["info"] * 2)
    return {
        "ok": counts["error"] == 0,
        "score": score,
        "counts": counts,
        "findings": findings,
    }


def _macro_prefix_for_trigger(trig: Dict[str, Any]) -> str:
    ctx = f"{trig.get('name', '')} {trig.get('expression', '')}".lower()
    if "iowait" in ctx or "disk" in ctx or "io" in ctx:
        return "DISK.IO"
    if "cpu" in ctx:
        return "CPU.UTIL"
    if "mem" in ctx:
        return "MEM.UTIL"
    return "METRIC"


def _ensure_macro(ir: Dict[str, Any], name: str, value: str, description: str) -> None:
    if any(m["macro"] == name for m in ir["macros"]):
        return
    ir["macros"].append({"macro": name, "value": value, "type": "text", "description": description})


def apply_quick_fix(template: Dict[str, Any], *, fix_code: str, entity_id: str, param: str = "") -> Dict[str, Any]:
    """Apply a deterministic 1-click anti-fatigue quick fix and return the normalized template."""
    ir = deepcopy(normalize_template(template))
    candidate_ids = {entity_id, zabbix_uuid(entity_id)} if entity_id else set()
    trig = next((t for t in ir["triggers"] if t["id"] in candidate_ids), None)
    if trig is None:
        raise TemplateBuilderError("Entidade alvo do Quick Fix não encontrada", field="entity_id", code="not_found")

    prefix = _macro_prefix_for_trigger(trig)

    if fix_code == "volatile_last_function":
        macro_dur = f"{{${prefix}.DURATION}}"
        _ensure_macro(ir, macro_dur, "30m", "Janela sustentada para evitar falsos positivos")
        trig["expression"] = re.sub(r"last\(([^)]+)\)", rf"min(\1,{macro_dur})", trig["expression"], count=1)

    elif fix_code == "short_sustained_window":
        macro_dur = f"{{${prefix}.DURATION}}"
        _ensure_macro(ir, macro_dur, "30m", "Janela sustentada para ignorar picos legítimos de workload")
        trig["expression"] = _SHORT_WINDOW_RE.sub(rf",{macro_dur}\3", trig["expression"], count=1)

    elif fix_code == "missing_hysteresis":
        expr = trig["expression"]
        # Infer opposite comparison + safer margin
        m_num = re.search(r"([<>])\s*(\d+(?:\.\d+)?)", expr)
        m_macro = re.search(r"([<>])\s*(\{\$[A-Z0-9_.]+\})", expr)
        refs = extract_expression_item_refs(expr)
        ref_str = f"/{refs[0][0]}/{refs[0][1]}" if refs else "/TEMPLATE/item.key"
        if m_num:
            op, num = m_num.group(1), float(m_num.group(2))
            if op == ">":
                rec_val = str(int(max(1, round(num - 15))))
                trig["recovery_expression"] = f"max({ref_str},10m)<{rec_val}"
            else:
                rec_val = str(int(round(num + 15)))
                trig["recovery_expression"] = f"min({ref_str},10m)>{rec_val}"
        elif m_macro:
            op = m_macro.group(1)
            rec_macro = f"{{${prefix}.RECOVERY}}"
            _ensure_macro(ir, rec_macro, "75" if op == ">" else "30", "Limiar de recuperação (histerese anti-flapping)")
            trig["recovery_expression"] = f"max({ref_str},10m)<{rec_macro}" if op == ">" else f"min({ref_str},10m)>{rec_macro}"
        else:
            rec_macro = f"{{${prefix}.RECOVERY}}"
            _ensure_macro(ir, rec_macro, "75", "Limiar de recuperação (histerese)")
            trig["recovery_expression"] = f"max({ref_str},10m)<{rec_macro}"
        trig["recovery_mode"] = "recovery_expression"

    elif fix_code == "hardcoded_threshold":
        m = _HARDCODED_THRESHOLD_RE.search(trig["expression"])
        if m:
            op, raw_val, tail = m.group(1), m.group(2), m.group(3)
            macro_name = f"{{${prefix}.CRIT}}"
            _ensure_macro(ir, macro_name, raw_val, f"Limiar extraído da trigger '{trig['name']}'")
            trig["expression"] = (
                trig["expression"][: m.start()] + f"{op}{macro_name}{tail}" + trig["expression"][m.end() :]
            )

    elif fix_code == "undefined_macro":
        macro_name = param.strip()
        if not macro_name:
            found = re.findall(r"\{\$[A-Z0-9_.]+\}", trig["expression"])
            macro_name = found[0] if found else f"{{${prefix}.WARN}}"
        default_val = "30m" if "DUR" in macro_name else "75" if "REC" in macro_name else "85"
        _ensure_macro(ir, macro_name, default_val, f"Macro declarada automaticamente para '{trig['name']}'")

    else:
        raise TemplateBuilderError(f"Quick Fix desconhecido: {fix_code}", field="code")

    return normalize_template(ir)


def apply_all_anti_fatigue_fixes(template: Dict[str, Any]) -> Dict[str, Any]:
    """Apply all safe anti-fatigue quick fixes across every trigger in 1 click.

    Ideal when importing noisy third-party or legacy Zabbix templates. Runs up to
    3 passes (e.g. `last()` -> sustained `min()` -> hysteresis + macro extraction)
    plus fills operational data (`opdata`) on high/average triggers.
    """
    ir = deepcopy(normalize_template(template))
    before = lint_template(ir)
    applied: List[Dict[str, str]] = []
    seen_ops: set[tuple[str, str, str]] = set()

    for _ in range(3):
        report = lint_template(ir)
        progressed = False
        for finding in report["findings"]:
            qf = finding.get("quick_fix")
            fix_code = str(qf.get("code") or qf.get("fix_code") or "").strip() if isinstance(qf, dict) else ""
            entity_id = str(qf.get("entity_id") or "").strip() if isinstance(qf, dict) else ""
            if not fix_code or not entity_id:
                continue
            op_key = (fix_code, entity_id, str(qf.get("param") or ""))
            if op_key in seen_ops:
                continue
            try:
                ir = apply_quick_fix(
                    ir,
                    fix_code=fix_code,
                    entity_id=entity_id,
                    param=str(qf.get("param") or ""),
                )
                seen_ops.add(op_key)
                applied.append({
                    "fix_code": fix_code,
                    "entity_id": entity_id,
                    "label": qf.get("label") or finding.get("message", ""),
                    "finding": finding.get("message", ""),
                })
                progressed = True
            except TemplateBuilderError:
                continue
        if not progressed:
            break

    for trig in ir["triggers"]:
        prio = str(trig.get("priority") or "").lower()
        if prio in {"average", "high", "disaster"} and not str(trig.get("opdata") or "").strip():
            expr = str(trig.get("expression") or "")
            if "nodata(" not in expr:
                trig["opdata"] = "Atual: {ITEM.LASTVALUE1}"
                applied.append({
                    "fix_code": "add_opdata",
                    "entity_id": trig["id"],
                    "label": f"Adicionado opdata em '{trig['name']}'",
                    "finding": "Trigger sem dados operacionais (opdata)",
                })

    ir = normalize_template(ir)
    after = lint_template(ir)
    return {
        "template": ir,
        "before": before,
        "after": after,
        "applied_fixes": applied,
        "applied_count": len(applied),
    }
