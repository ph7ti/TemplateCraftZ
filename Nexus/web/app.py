import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import subprocess
import threading
from datetime import datetime, timedelta
from functools import wraps

from flask import Flask, request, jsonify, render_template

from core.config import load_api_config
from core.logger import read_logs
from core.agenda import (
    list_schedules,
    add_schedule,
    remove_schedule,
    parse_schedule_datetime,
    run_worker,
)

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CLI_PATH = os.path.join(ROOT_DIR, "cli", "cli.py")

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_CANCELLED = 2

_config = load_api_config()
API_TOKEN = _config["API_TOKEN"]
API_BIND = _config["API_BIND"]
API_PORT = int(_config["API_PORT"])

app = Flask(__name__)


def require_token(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not API_TOKEN:
            return jsonify({"error": "API_TOKEN não configurado no servidor"}), 503

        expected = f"Bearer {API_TOKEN}"
        if request.headers.get("Authorization") != expected:
            return jsonify({"error": "token inválido ou ausente"}), 401

        return fn(*args, **kwargs)

    return wrapper


def _run_cli(args, timeout=120):
    """Executa o CLI como subprocesso (usando sys.executable) e interpreta o exit code."""
    try:
        proc = subprocess.run(
            [sys.executable, CLI_PATH, "--no-input", *args],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=timeout,
        )
        return {
            "exit_code": proc.returncode,
            "stdout": proc.stdout or "",
            "stderr": proc.stderr or "",
            "timed_out": False,
        }
    except subprocess.TimeoutExpired:
        return {
            "exit_code": None,
            "stdout": "",
            "stderr": "tempo limite excedido",
            "timed_out": True,
        }


def _respond_exec(result, action):
    if result["timed_out"]:
        return jsonify({"action": action, "status": "timeout", "output": result["stderr"]}), 504

    if result["exit_code"] == EXIT_OK:
        return jsonify({"action": action, "status": "ok", "output": result["stdout"].strip()}), 200

    if result["exit_code"] == EXIT_CANCELLED:
        return jsonify({"action": action, "status": "cancelled", "output": result["stdout"].strip()}), 200

    return jsonify({
        "action": action,
        "status": "falha",
        "output": (result["stdout"] + result["stderr"]).strip(),
    }), 502


@app.post("/send")
@require_token
def send():
    return _respond_exec(_run_cli([]), action="send")


@app.post("/dry-run")
@require_token
def dry_run():
    return _respond_exec(_run_cli(["--dry-run"]), action="dry-run")


@app.post("/schedule")
@require_token
def schedule():
    data = request.get_json(silent=True) or {}
    delay = data.get("delay")

    if not isinstance(delay, int) or isinstance(delay, bool) or delay <= 0:
        return jsonify({"error": "campo 'delay' deve ser um inteiro positivo (minutos)"}), 400

    try:
        subprocess.Popen(
            [sys.executable, CLI_PATH, "--no-input", "--delay", str(delay)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError as e:
        return jsonify({"error": f"falha ao iniciar subprocesso: {e}"}), 500

    when = (datetime.now() + timedelta(minutes=delay)).strftime("%H:%M:%S")

    return jsonify({
        "status": "agendado",
        "delay_minutos": delay,
        "execucao_prevista": when,
    }), 202


@app.get("/logs")
@require_token
def logs():
    limit = request.args.get("limit", default=50, type=int)

    if limit <= 0:
        limit = 50

    rows = read_logs(limit=limit)

    return jsonify({"count": len(rows), "logs": rows}), 200


@app.get("/")
def index():
    """Interface web (página única). O HTML não contém segredos: a autenticação
    é feita pelo token informado no formulário de login."""
    return render_template("index.html")


@app.post("/login")
def login():
    """Valida o token informado no formulário da interface web."""
    data = request.get_json(silent=True) or {}
    token = data.get("token")

    if not API_TOKEN:
        return jsonify({"error": "API_TOKEN não configurado no servidor"}), 503

    if not token or token != API_TOKEN:
        return jsonify({"error": "token inválido"}), 401

    return jsonify({"ok": True}), 200


@app.get("/agenda")
@require_token
def agenda_list():
    """Lista os agendamentos pendentes (dia/horário)."""
    schedules = list_schedules()
    return jsonify({"count": len(schedules), "schedules": schedules}), 200


@app.post("/agenda")
@require_token
def agenda_add():
    """Cria um agendamento one-shot: {"date": "YYYY-MM-DD", "time": "HH:MM"}."""
    data = request.get_json(silent=True) or {}
    date_value = data.get("date")
    time_value = data.get("time")

    try:
        dt = parse_schedule_datetime(date_value, time_value)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    if dt <= datetime.now():
        return jsonify({"error": "o horário informado já passou"}), 400

    sched = add_schedule(dt)
    return jsonify(sched), 201


@app.delete("/agenda/<sched_id>")
@require_token
def agenda_remove(sched_id):
    """Remove um agendamento pelo id."""
    if remove_schedule(sched_id):
        return jsonify({"ok": True}), 200
    return jsonify({"error": "agendamento não encontrado"}), 404


def _fire_schedule(sched):
    """Dispara um agendamento vencido: executa o CLI como subprocesso (envio)."""
    subprocess.Popen(
        [sys.executable, CLI_PATH, "--no-input"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        stdin=subprocess.DEVNULL,
        start_new_session=True,
    )


def main():
    if API_BIND in ("0.0.0.0", "::") and not API_TOKEN:
        print(
            "ERRO: bind de rede (0.0.0.0) exige API_TOKEN configurado. "
            "Use 127.0.0.1 para uso local.",
            file=sys.stderr,
        )
        return 1

    stop_event = threading.Event()
    worker = threading.Thread(
        target=run_worker,
        args=(stop_event, _fire_schedule),
        daemon=True,
    )
    worker.start()

    print(f"[INFO] API web Nexus rodando em http://{API_BIND}:{API_PORT}")
    app.run(host=API_BIND, port=API_PORT)
    stop_event.set()
    return 0


if __name__ == "__main__":
    sys.exit(main())
