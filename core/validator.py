"""Zabbix syntax validators for keys, macros, intervals, UUIDs and expressions."""

from __future__ import annotations

import re
from typing import Any, List, Tuple

_KEY_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
_ZABBIX_UUID_RE = re.compile(r"^[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}$")
_INTERVAL_SIMPLE_RE = re.compile(r"^(?:0|\d+[smhdw]?)$")
_MACRO_NAME_RE = re.compile(r"^\{\$([A-Z0-9_.]+)(?::(?:\"[^\"]*\"|[^}]+))?\}$")
_LLD_MACRO_RE = re.compile(r"\{#[A-Z0-9_.]+\}")
_DURATION_RE = re.compile(r"^(?:0|\d+[smhdw]|\{\$.+\})$")


def is_valid_zabbix_uuid(value: Any) -> bool:
    return isinstance(value, str) and _ZABBIX_UUID_RE.match(value) is not None


def validate_zabbix_key(key: Any) -> Tuple[bool, str]:
    """Validate Zabbix item/LLD key syntax: key_name or key_name[param1,param2,...].

    Supports quoted params, nested brackets, Windows perf_counter paths, WMI queries,
    user macros ({$...}) and LLD macros ({#...}).
    """
    text = str(key or "").strip()
    if not text:
        return False, "Chave (key_) é obrigatória"
    if len(text) > 2048:
        return False, "Chave excede o limite de 2048 caracteres"

    bracket_idx = text.find("[")
    if bracket_idx == -1:
        if "]" in text:
            return False, "Chave contém ']' sem '[' correspondente"
        if not _KEY_NAME_RE.match(text):
            return False, f"Nome da chave contém caracteres inválidos: {text}"
        return True, ""

    key_name = text[:bracket_idx]
    if not key_name or not _KEY_NAME_RE.match(key_name):
        return False, f"Prefixo da chave inválido: {key_name}"
    if not text.endswith("]"):
        return False, "Chave com '[' deve terminar com ']'"

    # Check balanced brackets and double quotes inside parameter list
    in_quotes = False
    escaped = False
    depth = 0
    for idx, ch in enumerate(text[bracket_idx:], start=bracket_idx):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_quotes:
            escaped = True
            continue
        if ch == '"':
            in_quotes = not in_quotes
            continue
        if in_quotes:
            continue
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth < 0:
                return False, "Colchetes desbalanceados na chave"
            if depth == 0 and idx != len(text) - 1:
                return False, "Caracteres extras após o fechamento ']' da chave"

    if in_quotes:
        return False, "Aspas duplas não fechadas nos parâmetros da chave"
    if depth != 0:
        return False, "Colchetes não fechados nos parâmetros da chave"
    return True, ""


def validate_macro_name(value: Any) -> Tuple[bool, str]:
    text = str(value or "").strip()
    if not text:
        return False, "Nome da macro é obrigatório"
    if not _MACRO_NAME_RE.match(text):
        return (
            False,
            "Macro deve seguir o padrão {$NOME_DA_MACRO} (ou com contexto {$NOME:\"ctx\"}) usando letras maiúsculas, números, _ e .",
        )
    return True, ""


def validate_interval(value: Any, *, allow_zero: bool = False) -> Tuple[bool, str]:
    text = str(value or "").strip()
    if not text:
        return False, "Intervalo não pode ser vazio"
    # Allow user macro for interval (e.g. {$UPDATE.INTERVAL})
    if text.startswith("{$") and text.endswith("}"):
        return validate_macro_name(text)
    # Support flexible/scheduling intervals separated by ';' as long as base part is valid
    base = text.split(";")[0].strip()
    if not _INTERVAL_SIMPLE_RE.match(base):
        return False, "Intervalo inválido. Use formatos como 30s, 1m, 5m, 1h, 1d ou macro {$...}"
    if base == "0" and not allow_zero:
        return False, "Intervalo 0 só é permitido para itens dependentes ou traps"
    return True, ""


def validate_storage_period(value: Any) -> Tuple[bool, str]:
    text = str(value or "").strip()
    if not text:
        return False, "Período de retenção não pode ser vazio"
    if not _DURATION_RE.match(text):
        return False, "Período inválido. Use 0, 7d, 30d, 90d, 365d ou macro {$...}"
    return True, ""


def extract_expression_item_refs(expression: str) -> List[Tuple[str, str]]:
    """Extract (host_or_template, item_key) tuples from Zabbix 6.0+ trigger expressions.

    Matches patterns like: func(/Template Name/item.key[arg1,arg2], 5m)
    """
    refs: List[Tuple[str, str]] = []
    if not expression:
        return refs

    # Scan for /HostName/key_start
    i = 0
    n = len(expression)
    while i < n:
        # Must follow '(' or ',' or whitespace to avoid matching division operators
        if expression[i] == "/" and (i == 0 or expression[i - 1] in "(, \t\n"):
            second_slash = expression.find("/", i + 1)
            if second_slash == -1:
                i += 1
                continue
            host_part = expression[i + 1 : second_slash]
            if not host_part or any(c in host_part for c in "\n\r()"):
                i += 1
                continue
            # Read key starting at second_slash + 1
            j = second_slash + 1
            in_quotes = False
            escaped = False
            depth = 0
            while j < n:
                ch = expression[j]
                if escaped:
                    escaped = False
                    j += 1
                    continue
                if ch == "\\" and in_quotes:
                    escaped = True
                    j += 1
                    continue
                if ch == '"':
                    in_quotes = not in_quotes
                    j += 1
                    continue
                if not in_quotes:
                    if ch == "[":
                        depth += 1
                    elif ch == "]":
                        if depth == 0:
                            break
                        depth -= 1
                    elif depth == 0 and ch in ",) \t\n<>!=+-*":
                        break
                j += 1
            key_part = expression[second_slash + 1 : j].strip()
            if key_part:
                refs.append((host_part, key_part))
            i = j
            continue
        i += 1
    return refs


def contains_lld_macro(text: str) -> bool:
    return bool(text and _LLD_MACRO_RE.search(text))
