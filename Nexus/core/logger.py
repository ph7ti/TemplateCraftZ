import csv
import glob
import os
import threading
from contextlib import contextmanager
from datetime import datetime, timezone

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

# 📁 Diretório base = raiz do projeto (um nível acima de /core)
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

# 📁 Pasta de logs
LOG_DIR = os.path.join(BASE_DIR, "logs")

# Schema fixo do CSV (P1-3)
FIELDS = [
    "timestamp_utc",
    "local_time",
    "status",
    "outcome",
    "message",
    "attempts",
    "webhook_ok",
]

_thread_lock = threading.Lock()


@contextmanager
def _file_lock(lock_path):
    """Bloqueio de escrita por arquivo (POSIX via fcntl; fallback threading)."""
    os.makedirs(os.path.dirname(lock_path), exist_ok=True)

    if fcntl is not None:
        with open(lock_path, "a") as lock_file:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
    else:
        with _thread_lock:
            yield


def log_event(data: dict):
    """Grava um evento no CSV mensal com schema fixo.

    `data` pode conter: status, outcome, message, attempts, webhook_ok.
    `timestamp_utc` e `local_time` são preenchidos automaticamente.
    """
    now = datetime.now().astimezone()
    utc_now = datetime.now(timezone.utc)

    os.makedirs(LOG_DIR, exist_ok=True)

    filename = os.path.join(LOG_DIR, f"log_{now.strftime('%Y_%m')}.csv")
    lock_path = filename + ".lock"

    row = {
        "timestamp_utc": utc_now.isoformat(),
        "local_time": now.isoformat(),
        "status": data.get("status", ""),
        "outcome": data.get("outcome", ""),
        "message": data.get("message", ""),
        "attempts": data.get("attempts", ""),
        "webhook_ok": data.get("webhook_ok", ""),
    }

    with _file_lock(lock_path):
        file_exists = os.path.isfile(filename)

        with open(filename, "a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)

            if not file_exists:
                writer.writeheader()

            writer.writerow(row)


def _normalize_row(raw: dict) -> dict:
    """Normaliza uma linha (legacy ou nova) para o schema atual.

    Legado (baseline): timestamp,status,reason → mapeia reason para message.
    """
    return {
        "timestamp_utc": raw.get("timestamp_utc") or raw.get("timestamp") or "",
        "local_time": raw.get("local_time", ""),
        "status": raw.get("status", ""),
        "outcome": raw.get("outcome", ""),
        "message": raw.get("message") or raw.get("reason", ""),
        "attempts": raw.get("attempts", ""),
        "webhook_ok": raw.get("webhook_ok", ""),
    }


def read_logs(limit: int = None) -> list:
    """Lê os CSVs de log (novos e legados), do mais antigo ao mais recente.

    Com `limit`, devolve apenas os últimos `limit` registros.
    """
    rows = []

    if not os.path.isdir(LOG_DIR):
        return rows

    files = sorted(glob.glob(os.path.join(LOG_DIR, "log_*.csv")))

    for filename in files:
        with open(filename, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)

            for row in reader:
                rows.append(_normalize_row(row))

    if limit is not None:
        return rows[-limit:]

    return rows
