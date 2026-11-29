"""Guided Trigger Compiler & Human-Language Translator.

Compiles plain-Portuguese operational intent (`builder_meta`) into valid Zabbix 6.0+
problem expressions, hysteresis recovery expressions and time-window exclusions.
Used identically by the Guided Visual Mode and the Block Mode.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from .ir import TemplateBuilderError
from .validator import extract_expression_item_refs

_HHMM_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def _hhmm_to_zbx(value: str, default: str) -> str:
    text = str(value or default).strip()
    m = _HHMM_RE.match(text)
    if not m:
        raise TemplateBuilderError(
            f"Horário inválido '{text}'. Use o formato HH:MM (ex.: 01:00, 05:30).",
            field="exclude_window",
        )
    return f"{m.group(1)}{m.group(2)}00"


def _format_window_clause(start_hhmm: str, end_hhmm: str) -> str:
    start = _hhmm_to_zbx(start_hhmm, "01:00")
    end = _hhmm_to_zbx(end_hhmm, "05:00")
    if start < end:
        # Exclude [start, end) -> alert only when time < start OR time >= end
        return f"(time()<{start} or time()>={end})"
    # Overnight window (e.g. 22:00 -> 04:00) -> alert only when time >= end AND time < start
    return f"(time()>={end} and time()<{start})"


def compile_guided_trigger(meta: Dict[str, Any], *, template_ref: str = "TEMPLATE") -> Dict[str, Any]:
    """Compile human-friendly `builder_meta` into Zabbix trigger fields + human summary."""
    if not isinstance(meta, dict):
        raise TemplateBuilderError("Configuração guiada (builder_meta) inválida")

    item_key = str(meta.get("item_key") or "").strip()
    if not item_key:
        raise TemplateBuilderError("Selecione uma métrica (item) para a trigger", field="item_key")

    mode = str(meta.get("mode") or "sustained_above").strip()
    threshold = str(meta.get("threshold") if meta.get("threshold") is not None else "90").strip()
    duration = str(meta.get("duration") or "30m").strip()
    hysteresis_enabled = bool(meta.get("hysteresis_enabled", False))
    recovery_threshold = str(meta.get("recovery_threshold") if meta.get("recovery_threshold") is not None else "").strip()
    recovery_duration = str(meta.get("recovery_duration") or "10m").strip()
    exclude_window = bool(meta.get("exclude_window_enabled", False))
    exclude_start = str(meta.get("exclude_start") or "01:00").strip()
    exclude_end = str(meta.get("exclude_end") or "05:00").strip()
    item_label = str(meta.get("item_name") or item_key).strip()
    ref = f"/{template_ref}/{item_key}"

    recovery_mode = "expression"
    recovery_expression = ""
    manual_close = bool(meta.get("manual_close", False))
    opdata = str(meta.get("opdata") or "Atual: {ITEM.LASTVALUE1}").strip()

    if mode == "sustained_above":
        expr = f"min({ref},{duration})>{threshold}"
        summary = f"Avisar quando '{item_label}' ficar continuamente acima de {threshold} por {duration}"
        if hysteresis_enabled and recovery_threshold:
            recovery_mode = "recovery_expression"
            recovery_expression = f"max({ref},{recovery_duration})<{recovery_threshold}"
            summary += f", e só normalizar quando baixar de {recovery_threshold} por {recovery_duration}"
    elif mode == "sustained_below":
        expr = f"max({ref},{duration})<{threshold}"
        summary = f"Avisar quando '{item_label}' ficar continuamente abaixo de {threshold} por {duration}"
        if hysteresis_enabled and recovery_threshold:
            recovery_mode = "recovery_expression"
            recovery_expression = f"min({ref},{recovery_duration})>{recovery_threshold}"
            summary += f", e só normalizar quando subir acima de {recovery_threshold} por {recovery_duration}"
    elif mode == "avg_above":
        expr = f"avg({ref},{duration})>{threshold}"
        summary = f"Avisar quando a média de '{item_label}' ficar acima de {threshold} durante {duration}"
        if hysteresis_enabled and recovery_threshold:
            recovery_mode = "recovery_expression"
            recovery_expression = f"avg({ref},{recovery_duration})<{recovery_threshold}"
            summary += f", normalizando quando a média baixar de {recovery_threshold} em {recovery_duration}"
    elif mode == "percentile95_above":
        expr = f"percentile({ref},{duration},95)>{threshold}"
        summary = f"Avisar quando 95% das coletas de '{item_label}' ficarem acima de {threshold} em {duration}"
        if hysteresis_enabled and recovery_threshold:
            recovery_mode = "recovery_expression"
            recovery_expression = f"percentile({ref},{recovery_duration},95)<{recovery_threshold}"
            summary += f", normalizando abaixo de {recovery_threshold} em {recovery_duration}"
    elif mode == "nodata":
        expr = f"nodata({ref},{duration})=1"
        opdata = ""
        summary = f"Avisar quando '{item_label}' ficar sem enviar dados por {duration}"
    elif mode == "value_dropped":
        expr = f"change({ref})<0"
        manual_close = bool(meta.get("manual_close", True))
        summary = f"Avisar quando '{item_label}' diminuir abruptamente (ex.: reinicialização)"
    elif mode == "event_detected":
        expr = f"nodata({ref},{duration})=0"
        opdata = ""
        manual_close = bool(meta.get("manual_close", True))
        summary = f"Avisar quando um evento for detectado em '{item_label}' nos últimos {duration}"
    elif mode == "text_not_equals":
        quoted = threshold if (threshold.startswith('"') and threshold.endswith('"')) else f'"{threshold}"'
        expr = f"last({ref})<>{quoted}"
        summary = f"Avisar quando '{item_label}' for diferente de {quoted}"
    else:
        raise TemplateBuilderError(f"Modo de condição desconhecido: {mode}", field="mode")

    if exclude_window:
        clause = _format_window_clause(exclude_start, exclude_end)
        expr = f"{expr} and {clause}"
        summary += f" (ignorando janela {exclude_start}–{exclude_end})"

    normalized_meta = {
        "item_key": item_key,
        "item_name": item_label,
        "mode": mode,
        "threshold": threshold,
        "duration": duration,
        "hysteresis_enabled": hysteresis_enabled,
        "recovery_threshold": recovery_threshold,
        "recovery_duration": recovery_duration,
        "exclude_window_enabled": exclude_window,
        "exclude_start": exclude_start,
        "exclude_end": exclude_end,
        "manual_close": manual_close,
    }

    return {
        "expression": expr,
        "recovery_mode": recovery_mode,
        "recovery_expression": recovery_expression,
        "opdata": opdata,
        "manual_close": manual_close,
        "human_summary": summary + ".",
        "builder_meta": normalized_meta,
    }


def infer_guided_meta(trigger: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Accurately infer `builder_meta` from any Zabbix 6.0+ expression (including keys with /, commas, brackets and quotes)."""
    if isinstance(trigger.get("builder_meta"), dict) and trigger["builder_meta"].get("item_key"):
        return trigger["builder_meta"]

    expr = str(trigger.get("expression") or "").strip()
    if not expr:
        return None

    refs = extract_expression_item_refs(expr)
    if not refs:
        return None
    host_name, item_key = refs[0]

    exclude_enabled = False
    exclude_start = "01:00"
    exclude_end = "05:00"
    win_match = re.search(r"and\s*\(time\(\)<(\d{6})\s+or\s+time\(\)>=?(\d{6})\)", expr)
    if win_match:
        exclude_enabled = True
        s, e = win_match.group(1), win_match.group(2)
        exclude_start = f"{s[:2]}:{s[2:4]}"
        exclude_end = f"{e[:2]}:{e[2:4]}"
        expr_core = expr[: win_match.start()].strip()
    else:
        expr_core = expr

    ref_literal = f"/{host_name}/{item_key}"
    escaped_ref = re.escape(ref_literal)

    # Match min/max/avg(/Host/key, duration) >|<|=|<> threshold
    m = re.match(rf"^(min|max|avg)\({escaped_ref},\s*([^,)]+)\)\s*([<>]=?|=|<>)\s*(.+)$", expr_core)
    if m:
        fn, dur, op, thr = m.group(1), m.group(2).strip(), m.group(3).strip(), m.group(4).strip()
        if fn == "min" and op.startswith(">"):
            mode = "sustained_above"
        elif fn == "max" and (op.startswith("<") or (op == "=" and thr == "0")):
            mode = "sustained_below"
            if op == "=" and thr == "0":
                thr = "1"
        elif fn == "avg":
            mode = "avg_above"
        else:
            mode = "sustained_above"

        rec_expr = str(trigger.get("recovery_expression") or "")
        rec_thr = ""
        rec_dur = "10m"
        rm = re.search(rf"{escaped_ref},\s*([^,)]+)\)\s*[<>]=?\s*(.+)$", rec_expr)
        if rm:
            rec_dur, rec_thr = rm.group(1).strip(), rm.group(2).strip()
        return {
            "item_key": item_key,
            "mode": mode,
            "threshold": thr,
            "duration": dur,
            "hysteresis_enabled": trigger.get("recovery_mode") == "recovery_expression" and bool(rec_thr),
            "recovery_threshold": rec_thr,
            "recovery_duration": rec_dur,
            "exclude_window_enabled": exclude_enabled,
            "exclude_start": exclude_start,
            "exclude_end": exclude_end,
            "manual_close": bool(trigger.get("manual_close", False)),
        }

    m_pct = re.match(rf"^percentile\({escaped_ref},\s*([^,]+),\s*95\)\s*>\s*(.+)$", expr_core)
    if m_pct:
        return {
            "item_key": item_key,
            "mode": "percentile95_above",
            "duration": m_pct.group(1).strip(),
            "threshold": m_pct.group(2).strip(),
            "hysteresis_enabled": False,
            "recovery_threshold": "",
            "recovery_duration": "10m",
            "exclude_window_enabled": exclude_enabled,
            "exclude_start": exclude_start,
            "exclude_end": exclude_end,
            "manual_close": bool(trigger.get("manual_close", False)),
        }

    m_nodata = re.match(rf"^nodata\({escaped_ref},\s*([^,)]+)\)\s*=\s*([01])$", expr_core)
    if m_nodata:
        return {
            "item_key": item_key,
            "mode": "event_detected" if m_nodata.group(2) == "0" else "nodata",
            "duration": m_nodata.group(1).strip(),
            "threshold": "",
            "hysteresis_enabled": False,
            "recovery_threshold": "",
            "recovery_duration": "10m",
            "exclude_window_enabled": exclude_enabled,
            "exclude_start": exclude_start,
            "exclude_end": exclude_end,
            "manual_close": bool(trigger.get("manual_close", False)),
        }

    m_chg = re.match(rf"^change\({escaped_ref}\)\s*<\s*0$", expr_core)
    if m_chg:
        return {
            "item_key": item_key,
            "mode": "value_dropped",
            "duration": "10m",
            "threshold": "0",
            "hysteresis_enabled": False,
            "recovery_threshold": "",
            "recovery_duration": "10m",
            "exclude_window_enabled": exclude_enabled,
            "exclude_start": exclude_start,
            "exclude_end": exclude_end,
            "manual_close": bool(trigger.get("manual_close", True)),
        }

    m_text = re.match(rf"^last\({escaped_ref}\)\s*<>\s*(.+)$", expr_core)
    if m_text:
        thr = m_text.group(1).strip().strip('"')
        return {
            "item_key": item_key,
            "mode": "text_not_equals",
            "duration": "5m",
            "threshold": thr,
            "hysteresis_enabled": False,
            "recovery_threshold": "",
            "recovery_duration": "10m",
            "exclude_window_enabled": exclude_enabled,
            "exclude_start": exclude_start,
            "exclude_end": exclude_end,
            "manual_close": bool(trigger.get("manual_close", False)),
        }

    # Even for complex custom expressions, preserve exact bound item_key
    return {
        "item_key": item_key,
        "mode": "sustained_above",
        "threshold": "90",
        "duration": "30m",
        "hysteresis_enabled": trigger.get("recovery_mode") == "recovery_expression",
        "recovery_threshold": "",
        "recovery_duration": "10m",
        "exclude_window_enabled": exclude_enabled,
        "exclude_start": exclude_start,
        "exclude_end": exclude_end,
        "manual_close": bool(trigger.get("manual_close", False)),
    }
