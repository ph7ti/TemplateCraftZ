"""Agendamento recorrente diário (P2-1).

Calcula o próximo horário de disparo em dias úteis, pulando fins de semana
e feriados configuráveis. Mantém um estado simples (JSON) do último disparo
para evitar re-disparo após reinício.
"""

import datetime
import json
from pathlib import Path

STATE_FILE = Path.home() / ".nexus_schedule.json"


def parse_times(value):
    """Converte '08:45,13:00,14:20,18:00' em lista ordenada de (hora, minuto)."""
    if not value:
        return []

    result = set()

    for part in str(value).split(","):
        part = part.strip()
        if not part:
            continue

        try:
            hora, minuto = part.split(":")
            hora, minuto = int(hora), int(minuto)
        except ValueError:
            raise ValueError(f"Horário inválido no SCHEDULE: {part!r}") from None

        if not (0 <= hora <= 23 and 0 <= minuto <= 59):
            raise ValueError(f"Horário fora do intervalo no SCHEDULE: {part!r}")

        result.add((hora, minuto))

    return sorted(result)


def parse_holidays(value):
    """Converte '2026-01-01,2026-12-25' em conjunto de datetime.date."""
    if not value:
        return set()

    result = set()

    for part in str(value).split(","):
        part = part.strip()
        if not part:
            continue

        try:
            result.add(datetime.date.fromisoformat(part))
        except ValueError:
            raise ValueError(f"Feriado inválido: {part!r}") from None

    return result


def is_business_day(day, holidays=None):
    """True se o dia é dia útil (segunda a sexta) e não é feriado."""
    holidays = holidays or set()
    return day.weekday() < 5 and day.date() not in holidays


def next_run(times, now=None, holidays=None):
    """Calcula o próximo datetime de disparo em dia útil.

    `times` = lista ordenada de (hora, minuto).
    Retorna o próximo datetime, ou None se não houver horários.
    """
    if not times:
        return None

    now = now or datetime.datetime.now()
    holidays = holidays or set()

    # varre até 366 dias à frente (cobre feriados/anos bissextos extremos)
    for offset in range(366):
        day = now + datetime.timedelta(days=offset)

        if not is_business_day(day, holidays):
            continue

        for hora, minuto in times:
            candidate = day.replace(hour=hora, minute=minuto, second=0, microsecond=0)
            if candidate > now:
                return candidate

    return None


def load_last_run():
    """Lê o timestamp do último disparo persistido (ou None)."""
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return datetime.datetime.fromisoformat(data["last_run"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def save_last_run(dt):
    """Persiste o timestamp do último disparo."""
    try:
        STATE_FILE.write_text(
            json.dumps({"last_run": dt.isoformat()}), encoding="utf-8"
        )
    except OSError:
        pass
