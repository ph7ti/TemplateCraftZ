"""Anti-Fatigue Trigger Simulator (Pure Domain Engine).

Evaluates any Zabbix 6.0/6.4/7.0 trigger expression + recovery_expression + macros
against realistic operational stress scenarios (short CPU/IO spikes, sustained overload,
flapping oscillation around threshold, backup window workload, and reboot/event spikes),
comparing the configured trigger against a naive `last()` trigger to demonstrate
alert-fatigue reduction visually before publishing to Zabbix.
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional, Tuple

from .ir import TemplateBuilderError
from .validator import extract_expression_item_refs

_MACRO_REF_RE = re.compile(r"\{\$[A-Z0-9_.\-]+(?::\"[^\"]*\")?\}")
_DURATION_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*([smhdw]?)\s*$", re.IGNORECASE)
_TIME_WINDOW_OR_RE = re.compile(
    r"and\s*\(\s*time\(\)\s*<\s*(\d{6})\s+or\s+time\(\)\s*>=\s*(\d{6})\s*\)",
    re.IGNORECASE,
)
_TIME_WINDOW_AND_RE = re.compile(
    r"and\s*\(\s*time\(\)\s*>=\s*(\d{6})\s+and\s+time\(\)\s*<\s*(\d{6})\s*\)",
    re.IGNORECASE,
)
_FUNC_EXPR_RE = re.compile(
    r"^(min|max|avg|last|percentile|nodata|change)\(\s*(/[^/]+/.+?)\s*\)\s*([<>]=?|=|<>)\s*(.+)$",
    re.IGNORECASE,
)

SCENARIO_PRESETS: List[Dict[str, Any]] = [
    {
        "id": "short_spike",
        "title": "Pico curto de workload (4 min)",
        "subtitle": "Compilação, cron rápido ou deploy pontual — deve ser ignorado por triggers sustentadas.",
        "expected": "no_alert",
        "start_hour": 14,
        "duration_minutes": 60,
    },
    {
        "id": "sustained_overload",
        "title": "Sobrecarga sustentada real (45 min)",
        "subtitle": "Saturação prolongada seguida de normalização gradual — deve disparar e recuperar limpo.",
        "expected": "fires_and_recovers",
        "start_hour": 10,
        "duration_minutes": 90,
    },
    {
        "id": "flapping_oscillation",
        "title": "Oscilação / Flapping ao redor do limiar",
        "subtitle": "Métrica sobe e desce rapidamente perto do threshold — demonstra o valor da histerese.",
        "expected": "single_stable_alert",
        "start_hour": 15,
        "duration_minutes": 90,
    },
    {
        "id": "backup_window_load",
        "title": "Carga pesada na janela de backup (01:00–05:00)",
        "subtitle": "Saturação das 02:00 às 03:20 (dentro do backup) + incidente real às 06:00.",
        "expected": "suppressed_during_window",
        "start_hour": 1,
        "duration_minutes": 390,
    },
    {
        "id": "reboot_drop",
        "title": "Reinicialização / Queda abrupta",
        "subtitle": "Simula reinício do servidor (queda brusca de uptime ou evento crítico).",
        "expected": "fires_once",
        "start_hour": 3,
        "duration_minutes": 60,
    },
    {
        "id": "custom",
        "title": "Cenário personalizado",
        "subtitle": "Defina basal, pico, duração do pico e horário inicial livremente.",
        "expected": "custom",
        "start_hour": 10,
        "duration_minutes": 90,
    },
]


def list_simulation_scenarios() -> List[Dict[str, Any]]:
    return [dict(item) for item in SCENARIO_PRESETS]


def parse_zabbix_duration_minutes(value: str, default_minutes: int = 15) -> int:
    """Parse Zabbix duration tokens (e.g. '30m', '2h', '600', '1d') into minutes (>= 1)."""
    text = str(value or "").strip()
    if not text:
        return default_minutes
    # Handle count-based syntax like #5 -> treat as 5 minutes (1m interval)
    if text.startswith("#") and text[1:].isdigit():
        return max(1, int(text[1:]))
    m = _DURATION_RE.match(text)
    if not m:
        return default_minutes
    num = float(m.group(1))
    unit = (m.group(2) or "s").lower()
    if unit == "s":
        return max(1, int(round(num / 60.0)))
    if unit == "m":
        return max(1, int(round(num)))
    if unit == "h":
        return max(1, int(round(num * 60.0)))
    if unit == "d":
        return max(1, int(round(num * 1440.0)))
    if unit == "w":
        return max(1, int(round(num * 10080.0)))
    return default_minutes


def parse_zabbix_duration_seconds(value: str, default_seconds: float = 600.0) -> float:
    text = str(value or "").strip()
    m = _DURATION_RE.match(text)
    if not m:
        return default_seconds
    num = float(m.group(1))
    unit = (m.group(2) or "s").lower()
    mult = {"s": 1.0, "m": 60.0, "h": 3600.0, "d": 86400.0, "w": 604800.0}.get(unit, 1.0)
    return num * mult


def _build_macro_map(macros: Optional[List[Dict[str, Any]]], overrides: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    mapping: Dict[str, str] = {}
    for item in macros or []:
        name = str(item.get("macro") or "").strip()
        if name:
            mapping[name] = str(item.get("value") or "").strip()
    for k, v in (overrides or {}).items():
        if k and v is not None and str(v).strip() != "":
            mapping[str(k).strip()] = str(v).strip()
    return mapping


def resolve_macros(text: str, macro_map: Dict[str, str]) -> Tuple[str, Dict[str, str]]:
    used: Dict[str, str] = {}

    def _repl(match: re.Match[str]) -> str:
        token = match.group(0)
        if token in macro_map:
            used[token] = macro_map[token]
            return macro_map[token]
        # Strip context if exact macro not found
        base = token.split(":")[0] + "}" if ":" in token else token
        if base in macro_map:
            used[token] = macro_map[base]
            return macro_map[base]
        return token

    resolved = _MACRO_REF_RE.sub(_repl, str(text or ""))
    return resolved, used


def _split_top_level_args(arg_str: str) -> List[str]:
    """Split function arguments by comma respecting [...] and "..."."""
    parts: List[str] = []
    cur: List[str] = []
    bracket_depth = 0
    in_quotes = False
    escape = False
    for ch in arg_str:
        if escape:
            cur.append(ch)
            escape = False
            continue
        if ch == "\\" and in_quotes:
            cur.append(ch)
            escape = True
            continue
        if ch == '"':
            in_quotes = not in_quotes
            cur.append(ch)
            continue
        if not in_quotes:
            if ch == "[":
                bracket_depth += 1
            elif ch == "]" and bracket_depth > 0:
                bracket_depth -= 1
            elif ch == "," and bracket_depth == 0:
                parts.append("".join(cur).strip())
                cur = []
                continue
        cur.append(ch)
    if cur:
        parts.append("".join(cur).strip())
    return parts


def _parse_numeric_threshold(raw: str, default: float = 90.0) -> Tuple[float, bool]:
    """Parse numeric value or Zabbix time-unit literal (e.g. '10m' -> 600s)."""
    text = str(raw or "").strip().strip('"')
    try:
        return float(text), False
    except ValueError:
        pass
    m = _DURATION_RE.match(text)
    if m and m.group(2):
        return parse_zabbix_duration_seconds(text, default), True
    return default, False


def _extract_time_window(expr: str) -> Tuple[str, Optional[Dict[str, Any]]]:
    m_or = _TIME_WINDOW_OR_RE.search(expr)
    if m_or:
        s, e = m_or.group(1), m_or.group(2)
        cleaned = (expr[: m_or.start()] + expr[m_or.end() :]).strip()
        return cleaned, {
            "excluded_start_hhmm": f"{s[:2]}:{s[2:4]}",
            "excluded_end_hhmm": f"{e[:2]}:{e[2:4]}",
            "start_min": int(s[:2]) * 60 + int(s[2:4]),
            "end_min": int(e[:2]) * 60 + int(e[2:4]),
            "overnight": False,
        }
    m_and = _TIME_WINDOW_AND_RE.search(expr)
    if m_and:
        e, s = m_and.group(1), m_and.group(2)
        cleaned = (expr[: m_and.start()] + expr[m_and.end() :]).strip()
        return cleaned, {
            "excluded_start_hhmm": f"{s[:2]}:{s[2:4]}",
            "excluded_end_hhmm": f"{e[:2]}:{e[2:4]}",
            "start_min": int(s[:2]) * 60 + int(s[2:4]),
            "end_min": int(e[:2]) * 60 + int(e[2:4]),
            "overnight": True,
        }
    return expr.strip(), None


def _parse_clause(expr: str, default_threshold: float = 90.0) -> Optional[Dict[str, Any]]:
    cleaned = str(expr or "").strip()
    if not cleaned:
        return None
    m = _FUNC_EXPR_RE.match(cleaned)
    if not m:
        return None
    func = m.group(1).lower()
    args = _split_top_level_args(m.group(2))
    op = m.group(3).strip()
    raw_thr = m.group(4).strip()

    item_ref = args[0] if args else ""
    duration_raw = args[1] if len(args) >= 2 else "1m"
    pct_val = float(args[2]) if (func == "percentile" and len(args) >= 3) else 95.0

    # If item_ref ends with comma-separated args inside group(2), handle gracefully
    duration_min = 1 if func in {"last", "change"} else parse_zabbix_duration_minutes(duration_raw, default_minutes=15)
    threshold, is_time_unit = _parse_numeric_threshold(raw_thr, default_threshold)

    return {
        "func": func,
        "item_ref": item_ref,
        "duration_raw": duration_raw if func not in {"last", "change"} else "1m",
        "duration_minutes": duration_min,
        "percentile": pct_val,
        "op": op,
        "threshold": threshold,
        "threshold_raw": raw_thr,
        "is_time_unit": is_time_unit,
    }


def _compare(lhs: float, op: str, rhs: float) -> bool:
    if op == ">":
        return lhs > rhs
    if op == ">=":
        return lhs >= rhs
    if op == "<":
        return lhs < rhs
    if op == "<=":
        return lhs <= rhs
    if op == "=":
        return abs(lhs - rhs) < 1e-9
    if op == "<>":
        return abs(lhs - rhs) >= 1e-9
    return False


def _eval_clause_at(clause: Dict[str, Any], values: List[float], idx: int) -> bool:
    func = clause["func"]
    win_len = max(1, int(clause["duration_minutes"]))
    start = max(0, idx - win_len + 1)
    window = values[start : idx + 1]

    # For sustained functions (`min`, `max`, `avg`, `percentile`) with window > 1,
    # require enough samples or evaluate over available history cleanly:
    if func == "min":
        if idx + 1 < win_len:
            return False
        metric = min(window)
    elif func == "max":
        if idx + 1 < win_len:
            return False
        metric = max(window)
    elif func == "avg":
        if idx + 1 < win_len:
            return False
        metric = sum(window) / len(window)
    elif func == "percentile":
        if idx + 1 < win_len:
            return False
        s_win = sorted(window)
        p = max(0.0, min(100.0, clause.get("percentile", 95.0)))
        rank = max(0, min(len(s_win) - 1, int(math.ceil((p / 100.0) * len(s_win))) - 1))
        metric = s_win[rank]
    elif func == "last":
        metric = values[idx]
    elif func == "change":
        if idx == 0:
            return False
        metric = values[idx] - values[idx - 1]
    elif func == "nodata":
        # Convention in simulator: value > 0 represents event/data received, 0 means no event
        has_data = any(v > 0 for v in window)
        metric = 0.0 if has_data else 1.0
    else:
        metric = values[idx]

    return _compare(metric, clause["op"], clause["threshold"])


def _is_in_excluded_window(minute_of_day: int, window: Optional[Dict[str, Any]]) -> bool:
    if not window:
        return False
    m = minute_of_day % 1440
    start = window["start_min"]
    end = window["end_min"]
    if not window["overnight"]:
        return start <= m < end
    return m >= start or m < end


def _generate_series(
    scenario_id: str,
    clause: Dict[str, Any],
    recovery_clause: Optional[Dict[str, Any]],
    custom_params: Optional[Dict[str, Any]] = None,
) -> Tuple[List[float], int, str]:
    """Generate realistic 1-minute time series tailored to the trigger's scale and direction."""
    func = clause["func"]
    op = clause["op"]
    thr = clause["threshold"]
    rec_thr = recovery_clause["threshold"] if recovery_clause else None
    is_below = op in {"<", "<="} or func == "change"
    is_event = func == "nodata"

    custom = custom_params or {}
    preset = next((p for p in SCENARIO_PRESETS if p["id"] == scenario_id), SCENARIO_PRESETS[0])
    start_hour = int(custom.get("start_hour", preset["start_hour"])) % 24
    start_minute_of_day = start_hour * 60

    if is_event:
        # Event-based (nodata = 0 for log/eventlog, or nodata = 1 for missing data)
        total = 60
        values = [0.0] * total
        if scenario_id == "short_spike" and clause["threshold"] == 1:
            # 3 minutes of silence, then data resumes
            values = [1.0] * total
            for t in range(15, 19):
                values[t] = 0.0
        elif scenario_id == "reboot_drop" or clause["threshold"] == 0:
            # Critical event detected at minute 18 (e.g., Windows Event ID 6008 / kernel panic)
            values[18] = 1.0
        else:
            values = [1.0] * total
            for t in range(15, 48):
                values[t] = 0.0
        return values, start_minute_of_day, "evento"

    # Determine healthy baseline vs stress peak based on trigger direction & scale
    if func == "change" or (is_below and clause["is_time_unit"]):
        # Uptime style (seconds)
        unit = "s"
        total = 60
        values = [86400.0 + t * 60.0 for t in range(total)]
        if scenario_id in {"reboot_drop", "sustained_overload", "custom"}:
            reboot_at = int(custom.get("spike_start", 18))
            for t in range(reboot_at, total):
                values[t] = float((t - reboot_at) * 60 + 30)
        return values, start_minute_of_day, unit

    if is_below:
        # Low-value alert (e.g., free disk / availability < threshold)
        base_val = round(max(thr * 1.4, (rec_thr or thr) + 15.0), 1)
        peak_val = round(max(0.0, thr * 0.6), 1)
    else:
        # High-value alert (e.g., CPU %, I/O wait %, Memory %, latency)
        base_val = round(max(5.0, min(thr * 0.45, (rec_thr - 15.0) if rec_thr else thr * 0.45)), 1)
        peak_val = round(thr + max(5.0, thr * 0.08), 1)
        if thr <= 100.0 and peak_val > 100.0:
            peak_val = min(99.0, round(thr + (100.0 - thr) * 0.7, 1))

    if scenario_id == "custom":
        total = max(30, min(360, int(custom.get("total_minutes", 90))))
        base_val = float(custom.get("baseline", base_val))
        peak_val = float(custom.get("peak_value", peak_val))
        spike_dur = max(1, min(total - 10, int(custom.get("spike_minutes", 12))))
        spike_start = max(5, min(total - spike_dur - 2, int(custom.get("spike_start", 15))))
        values = [base_val] * total
        for t in range(spike_start, spike_start + spike_dur):
            values[t] = peak_val
        return values, start_minute_of_day, "%"

    if scenario_id == "short_spike":
        total = 60
        values = [base_val] * total
        for t in range(15, 19):  # 4-minute spike
            values[t] = peak_val
        return values, start_minute_of_day, "%"

    if scenario_id == "sustained_overload":
        sustained_dur = max(45, clause["duration_minutes"] + 15)
        total = min(240, sustained_dur + 45)
        values = [base_val] * total
        for t in range(10, 10 + sustained_dur):
            values[t] = peak_val
        # Gradual cool-down across recovery zone
        cool_start = 10 + sustained_dur
        mid_val = round(((rec_thr if rec_thr is not None else thr) + thr) / 2.0, 1)
        for t in range(cool_start, min(total, cool_start + 5)):
            values[t] = mid_val
        return values, start_minute_of_day, "%"

    if scenario_id == "flapping_oscillation":
        total = 90
        values = [base_val] * total
        # Hover right around threshold (between recovery_threshold and peak) to expose flapping
        between_val = round((thr + (rec_thr if rec_thr is not None else thr * 0.85)) / 2.0, 1)
        # First push into problem long enough to fire if duration <= 30m
        warmup = min(32, max(10, clause["duration_minutes"] + 2))
        for t in range(8, 8 + warmup):
            values[t] = peak_val
        # Now oscillate 3 min below threshold (but above recovery!) and 3 min above threshold
        osc_start = 8 + warmup
        for t in range(osc_start, min(total - 15, osc_start + 36)):
            phase = ((t - osc_start) // 3) % 2
            values[t] = between_val if phase == 0 else peak_val
        # Finally drop cleanly to baseline
        return values, start_minute_of_day, "%"

    if scenario_id == "backup_window_load":
        # 01:00 to 07:30 (390 minutes): heavy load 02:00-03:20 (inside backup) + real incident 05:30-06:30
        total = 390
        values = [base_val] * total
        for t in range(60, 140):  # 02:00 -> 03:20
            values[t] = peak_val
        incident_dur = max(45, min(90, clause["duration_minutes"] + 15))
        for t in range(270, min(total - 20, 270 + incident_dur)):  # 05:30 -> ...
            values[t] = peak_val
        return values, 60, "%"  # 01:00

    # Fallback reboot_drop for numeric metrics: sharp drop/spike at t=18
    total = 60
    values = [base_val] * total
    for t in range(18, 28):
        values[t] = peak_val
    return values, start_minute_of_day, "%"


def _fmt_hhmm(minute_of_day: int) -> str:
    m = minute_of_day % 1440
    return f"{m // 60:02d}:{m % 60:02d}"


def _run_state_machine(
    values: List[float],
    start_minute_of_day: int,
    problem_clause: Dict[str, Any],
    recovery_mode: str,
    recovery_clause: Optional[Dict[str, Any]],
    excluded_window: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    states: List[str] = []
    suppressed_points = 0
    events: List[Dict[str, Any]] = []
    in_problem = False
    problem_count = 0
    recovery_count = 0

    for idx in range(len(values)):
        mod = start_minute_of_day + idx
        in_excluded = _is_in_excluded_window(mod, excluded_window)
        raw_problem = _eval_clause_at(problem_clause, values, idx)
        problem_now = raw_problem and not in_excluded

        if raw_problem and in_excluded:
            suppressed_points += 1

        if not in_problem:
            if problem_now:
                in_problem = True
                problem_count += 1
                events.append({
                    "minute": idx,
                    "time": _fmt_hhmm(mod),
                    "type": "problem",
                    "value": values[idx],
                    "label": f"Problema aberto ({values[idx]})",
                })
        else:
            if recovery_mode == "none":
                pass  # stays open until manual close
            elif recovery_mode == "recovery_expression" and recovery_clause is not None:
                if not problem_now and _eval_clause_at(recovery_clause, values, idx):
                    in_problem = False
                    recovery_count += 1
                    events.append({
                        "minute": idx,
                        "time": _fmt_hhmm(mod),
                        "type": "recovery",
                        "value": values[idx],
                        "label": f"Recuperado por histerese ({values[idx]})",
                    })
            else:
                if not problem_now:
                    in_problem = False
                    recovery_count += 1
                    events.append({
                        "minute": idx,
                        "time": _fmt_hhmm(mod),
                        "type": "recovery",
                        "value": values[idx],
                        "label": f"Recuperado ({values[idx]})",
                    })

        if in_problem:
            states.append("problem")
        elif raw_problem and in_excluded:
            states.append("suppressed")
        else:
            states.append("ok")

    return {
        "states": states,
        "events": events,
        "problem_count": problem_count,
        "recovery_count": recovery_count,
        "suppressed_points": suppressed_points,
        "problem_minutes": sum(1 for s in states if s == "problem"),
    }


def simulate_trigger(
    trigger: Dict[str, Any],
    *,
    macros: Optional[List[Dict[str, Any]]] = None,
    scenario_id: str = "short_spike",
    custom_params: Optional[Dict[str, Any]] = None,
    macro_overrides: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Simulate a trigger against a stress scenario and return timeline + anti-fatigue verdict."""
    if not isinstance(trigger, dict):
        raise TemplateBuilderError("Trigger inválida para simulação.")

    raw_expr = str(trigger.get("expression") or "").strip()
    if not raw_expr:
        raise TemplateBuilderError("A trigger não possui expressão para simular.", field="expression")

    macro_map = _build_macro_map(macros, macro_overrides)
    resolved_expr, used_macros = resolve_macros(raw_expr, macro_map)
    core_expr, excluded_window = _extract_time_window(resolved_expr)
    problem_clause = _parse_clause(core_expr)
    if problem_clause is None:
        raise TemplateBuilderError(
            "Expressão composta avançada ainda não suportada pelo simulador visual. "
            "Use uma expressão com min/max/avg/last/percentile/nodata/change.",
            field="expression",
        )

    recovery_mode = str(trigger.get("recovery_mode") or "expression").strip().lower()
    raw_rec = str(trigger.get("recovery_expression") or "").strip()
    resolved_rec, rec_macros = resolve_macros(raw_rec, macro_map)
    used_macros.update(rec_macros)
    recovery_clause = _parse_clause(resolved_rec, default_threshold=problem_clause["threshold"]) if (
        recovery_mode == "recovery_expression" and resolved_rec
    ) else None

    values, start_mod, unit = _generate_series(scenario_id, problem_clause, recovery_clause, custom_params)

    actual = _run_state_machine(
        values=values,
        start_minute_of_day=start_mod,
        problem_clause=problem_clause,
        recovery_mode=recovery_mode,
        recovery_clause=recovery_clause,
        excluded_window=excluded_window,
    )

    # Naive comparison: same metric/operator/threshold, but using instant `last()` with no hysteresis & no time window
    naive_clause = dict(problem_clause)
    if problem_clause["func"] in {"min", "max", "avg", "percentile"}:
        naive_clause["func"] = "last"
        naive_clause["duration_minutes"] = 1
    naive = _run_state_machine(
        values=values,
        start_minute_of_day=start_mod,
        problem_clause=naive_clause,
        recovery_mode="expression",
        recovery_clause=None,
        excluded_window=None,
    )

    # Build human verdict in Portuguese
    verdict_status = "ok"
    if scenario_id == "short_spike":
        if actual["problem_count"] == 0:
            verdict_status = "protected"
            verdict_title = "Protegido contra fadiga! Pico curto ignorado."
            verdict_detail = (
                f"Sua trigger abriu 0 alertas durante o pico de 4 min "
                f"(uma trigger instantânea last() teria aberto {naive['problem_count']} alerta(s) falso-positivo)."
            )
        else:
            verdict_status = "warning"
            verdict_title = "Atenção: pico curto gerou alerta falso-positivo!"
            verdict_detail = (
                f"Sua trigger disparou {actual['problem_count']} vez(es) em um pico de apenas 4 min. "
                "Recomendação: use min(..., {$...DURATION}) com janela de 15m ou 30m."
            )
    elif scenario_id == "flapping_oscillation":
        if actual["problem_count"] <= 1 and naive["problem_count"] > actual["problem_count"]:
            verdict_status = "protected"
            verdict_title = "Histerese / janela sustentada bloqueou o flapping!"
            verdict_detail = (
                f"Sua trigger gerou apenas {actual['problem_count']} alerta estável "
                f"(contra {naive['problem_count']} aberturas/fechamentos de uma trigger sem proteção)."
            )
        elif actual["problem_count"] > 1:
            verdict_status = "warning"
            verdict_title = f"Risco de flapping: {actual['problem_count']} disparos repetidos!"
            verdict_detail = (
                "A trigger abriu e fechou repetidamente perto do limiar. "
                "Ative a Histerese (recovery_expression) com margem de 10–15 pontos abaixo do limiar."
            )
        else:
            verdict_status = "ok"
            verdict_title = "Oscilação absorvida pela janela sustentada."
            verdict_detail = (
                f"0 alertas disparados durante a oscilação (trigger ingênua teria aberto {naive['problem_count']} vezes)."
            )
    elif scenario_id == "backup_window_load":
        if actual["suppressed_points"] > 0:
            verdict_status = "protected"
            verdict_title = "Janela de backup respeitada com sucesso!"
            verdict_detail = (
                f"{actual['suppressed_points']} min de sobrecarga na janela "
                f"{excluded_window['excluded_start_hhmm']}–{excluded_window['excluded_end_hhmm']} foram suprimidos, "
                f"e a carga fora da janela gerou {actual['problem_count']} alerta(s)."
            )
        else:
            verdict_status = "warning"
            verdict_title = "Sem exclusão de janela de backup configurada."
            verdict_detail = (
                f"A trigger abriu {actual['problem_count']} alerta(s), inclusive durante o horário de backup (02:00–03:20). "
                "Ative 'Ignorar janela de backup' no Modo Visual Guiado se este host executa rotinas noturnas."
            )
    elif scenario_id == "sustained_overload":
        if actual["problem_count"] >= 1:
            verdict_status = "protected"
            verdict_title = "Sobrecarga real detectada e tratada corretamente."
            verdict_detail = (
                f"Disparou após sustentar a condição ({actual['problem_count']} abertura, "
                f"{actual['recovery_count']} recuperação, {actual['problem_minutes']} min em problema)."
            )
        else:
            verdict_status = "warning"
            verdict_title = "Atenção: sobrecarga sustentada não disparou alerta."
            verdict_detail = "Verifique se a duração configurada não está longa demais para o cenário testado."
    else:
        verdict_status = "protected" if actual["problem_count"] <= 1 else "warning"
        verdict_title = (
            f"Simulação concluída: {actual['problem_count']} alerta(s) aberto(s)."
        )
        verdict_detail = (
            f"Comparativo: trigger ingênua last() abriria {naive['problem_count']} alerta(s) no mesmo cenário."
        )

    noise_reduction_pct = 0
    if naive["problem_count"] > 0:
        noise_reduction_pct = max(
            0,
            int(round(((naive["problem_count"] - actual["problem_count"]) / naive["problem_count"]) * 100)),
        )

    refs = extract_expression_item_refs(raw_expr)
    item_key = refs[0][1] if refs else ""

    points = [
        {
            "minute": idx,
            "time": _fmt_hhmm(start_mod + idx),
            "value": values[idx],
            "state": actual["states"][idx],
            "naive_state": naive["states"][idx],
            "in_excluded_window": _is_in_excluded_window(start_mod + idx, excluded_window),
        }
        for idx in range(len(values))
    ]

    return {
        "scenario_id": scenario_id,
        "trigger_name": str(trigger.get("name") or ""),
        "item_key": item_key,
        "unit": unit,
        "resolved_expression": resolved_expr,
        "resolved_recovery_expression": resolved_rec,
        "used_macros": used_macros,
        "threshold": problem_clause["threshold"],
        "recovery_threshold": recovery_clause["threshold"] if recovery_clause else None,
        "duration_minutes": problem_clause["duration_minutes"],
        "func": problem_clause["func"],
        "op": problem_clause["op"],
        "excluded_window": excluded_window,
        "verdict": {
            "status": verdict_status,
            "title": verdict_title,
            "detail": verdict_detail,
        },
        "metrics": {
            "alerts_fired": actual["problem_count"],
            "recoveries": actual["recovery_count"],
            "problem_minutes": actual["problem_minutes"],
            "suppressed_minutes": actual["suppressed_points"],
            "naive_alerts_fired": naive["problem_count"],
            "noise_reduction_pct": noise_reduction_pct,
        },
        "events": actual["events"],
        "points": points,
    }
