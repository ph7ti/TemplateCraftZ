"""Agenda de apontamentos one-shot (dia + horário determinados).

Persiste os agendamentos em ~/.nexus_agenda.json, com bloqueio por arquivo
para permitir uso concorrente (API web e GUI). Quando o horário chega, o
agendamento é "reivindicado" (marcado como disparado) exatamente uma vez e
o disparo é feito por quem o reivindicou — evitando envios duplicados.

Cada agendamento: {"id", "datetime" (ISO), "created_at", "status"}.
Status: "pending" -> "fired".
"""

import datetime
import json
import os
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

AGENDA_FILE = Path.home() / ".nexus_agenda.json"
LOCK_FILE = Path.home() / ".nexus_agenda.json.lock"

_thread_lock = threading.Lock()


@contextmanager
def _locked():
    """Bloqueio de escrita (POSIX via fcntl; fallback threading no Windows)."""
    if fcntl is not None:
        with open(LOCK_FILE, "a") as lock_file:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
    else:
        with _thread_lock:
            yield


def _load() -> dict:
    if not AGENDA_FILE.exists():
        return {"schedules": []}

    try:
        with open(AGENDA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return {"schedules": []}

    if not isinstance(data, dict) or not isinstance(data.get("schedules"), list):
        return {"schedules": []}

    return data


def _save(data: dict) -> None:
    tmp = AGENDA_FILE.with_name(AGENDA_FILE.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, AGENDA_FILE)

    try:
        os.chmod(AGENDA_FILE, 0o600)
    except OSError:
        pass


def parse_schedule_datetime(date_value, time_value) -> datetime.datetime:
    """Combina 'YYYY-MM-DD' + 'HH:MM' em um datetime. Levanta ValueError se inválido."""
    try:
        dia = datetime.datetime.strptime(date_value, "%Y-%m-%d")
    except (ValueError, TypeError):
        raise ValueError(f"Data inválida: {date_value!r} (use YYYY-MM-DD)") from None

    try:
        hora, minuto = str(time_value).split(":")
        hora, minuto = int(hora), int(minuto)
    except (ValueError, AttributeError):
        raise ValueError(f"Horário inválido: {time_value!r} (use HH:MM)") from None

    if not (0 <= hora <= 23 and 0 <= minuto <= 59):
        raise ValueError(f"Horário fora do intervalo: {time_value!r} (use HH:MM)")

    return dia.replace(hour=hora, minute=minuto, second=0, microsecond=0)


def list_schedules(include_fired: bool = False) -> list:
    """Lista os agendamentos ordenados. Por padrão, só os pendentes."""
    with _locked():
        data = _load()

    schedules = data["schedules"]
    if not include_fired:
        schedules = [s for s in schedules if s.get("status") == "pending"]

    return sorted(schedules, key=lambda s: s.get("datetime", ""))


def add_schedule(dt: datetime.datetime) -> dict:
    """Adiciona um agendamento one-shot e o retorna."""
    sched = {
        "id": uuid.uuid4().hex,
        "datetime": dt.isoformat(),
        "created_at": datetime.datetime.now().isoformat(),
        "status": "pending",
    }

    with _locked():
        data = _load()
        data["schedules"].append(sched)
        _save(data)

    return sched


def remove_schedule(sched_id: str) -> bool:
    """Remove um agendamento pelo id. Retorna True se algo foi removido."""
    with _locked():
        data = _load()
        before = len(data["schedules"])
        data["schedules"] = [s for s in data["schedules"] if s.get("id") != sched_id]
        _save(data)

    return len(data["schedules"]) < before


def claim_due(now: datetime.datetime = None) -> list:
    """Marca como disparados os agendamentos pendentes cujo horário chegou.

    Retorna a lista dos que foram marcados (para que o chamador dispare).
    A operação é atômica sob o lock: cada agendamento é disparado uma única vez.
    """
    now = now or datetime.datetime.now()
    claimed = []

    with _locked():
        data = _load()

        for sched in data["schedules"]:
            if sched.get("status") != "pending":
                continue

            try:
                when = datetime.datetime.fromisoformat(sched["datetime"])
            except (ValueError, TypeError):
                sched["status"] = "error"
                continue

            if when <= now:
                sched["status"] = "fired"
                sched["fired_at"] = now.isoformat()
                claimed.append(sched)

        _save(data)

    return claimed


def run_worker(stop_event, fire_callback, poll_interval: float = 10.0) -> None:
    """Loop que dispara agendamentos vencidos.

    `fire_callback(schedule)` é chamado (em thread própria do chamador) para
    cada agendamento reivindicado. Executa até `stop_event` ser setado.
    """
    while not stop_event.is_set():
        try:
            for sched in claim_due():
                try:
                    fire_callback(sched)
                except Exception:
                    pass  # erros de disparo não derrubam o worker
        except Exception:
            pass  # nunca derruba o loop

        stop_event.wait(poll_interval)
