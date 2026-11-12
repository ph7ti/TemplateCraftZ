#!/usr/bin/env bash
set -euo pipefail

# =============================================================
# start_web.sh — inicialização do serviço web Nexus
#
# Inicia web/app.py com as configurações de ~/.nexus_web.env,
# gravando o PID em ~/.nexus_web.pid e o log em ~/.nexus_web.log.
# Evita iniciar uma segunda instância.
# =============================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
APP="$PROJECT_DIR/web/app.py"
WEB_CONFIG="$HOME/.nexus_web.env"
WEB_PID_FILE="$HOME/.nexus_web.pid"
WEB_LOG="$HOME/.nexus_web.log"

if [[ -x "$PROJECT_DIR/.venv/bin/python" ]]; then
  PYTHON="$PROJECT_DIR/.venv/bin/python"
else
  PYTHON="$(command -v python3 || command -v python)"
fi

usage() {
  cat <<'EOF'
Uso: scripts/start_web.sh [opções]

Inicia o serviço web do Nexus com a configuração de ~/.nexus_web.env.

Opções:
  -h, --help   Exibe esta ajuda.
EOF
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  usage
  exit 0
fi

# -------------------------------------------------------------
# Helpers
# -------------------------------------------------------------
config_value() {
  local key="$1" line=""
  line="$(grep -E "^${key}=" "$WEB_CONFIG" 2>/dev/null | tail -n1 || true)"
  printf '%s\n' "${line#*=}"
}

health_host() {
  case "$1" in
    0.0.0.0|::|localhost) printf '127.0.0.1' ;;
    *) printf '%s' "$1" ;;
  esac
}

is_our_process() {
  local pid="$1"
  [[ -n "$pid" && "$pid" =~ ^[0-9]+$ ]] || return 1
  kill -0 "$pid" 2>/dev/null || return 1
  if [[ -r "/proc/$pid/cmdline" ]]; then
    tr '\0' ' ' < "/proc/$pid/cmdline" | grep -qF "web/app.py" || return 1
  fi
  return 0
}

http_status() {
  local host="$1" port="$2"
  "$PYTHON" - "$host" "$port" <<'PY'
import sys
from http.client import HTTPConnection
host, port = sys.argv[1], int(sys.argv[2])
try:
    conn = HTTPConnection(host, port, timeout=3)
    conn.request("GET", "/logs")
    resp = conn.getresponse()
    print(resp.status)
    conn.close()
except Exception:
    sys.exit(1)
PY
}

is_loopback() {
  case "$1" in
    localhost|127.*|::1) return 0 ;;
    *) return 1 ;;
  esac
}

# -------------------------------------------------------------
# Validações iniciais
# -------------------------------------------------------------
if [[ ! -f "$APP" ]]; then
  echo "[ERRO] aplicação não encontrada: $APP" >&2
  exit 1
fi

if ! "$PYTHON" -c "import flask" >/dev/null 2>&1; then
  echo "[ERRO] Flask não está instalado. Execute: pip install -r requirements.txt" >&2
  exit 1
fi

if [[ ! -f "$WEB_CONFIG" ]]; then
  echo "[ERRO] serviço não configurado. Execute scripts/setup_web.sh primeiro." >&2
  exit 1
fi

BIND="$(config_value API_BIND)"
PORT="$(config_value API_PORT)"
TOKEN="$(config_value API_TOKEN)"

if [[ -z "$BIND" || -z "$PORT" ]]; then
  echo "[ERRO] configuração incompleta em $WEB_CONFIG (API_BIND e API_PORT são obrigatórios)" >&2
  exit 1
fi

if ! [[ "$PORT" =~ ^[0-9]+$ ]] || (( PORT < 1 || PORT > 65535 )); then
  echo "[ERRO] porta inválida na configuração: '$PORT'" >&2
  exit 1
fi

if ! is_loopback "$BIND" && [[ -z "$TOKEN" ]]; then
  echo "[ERRO] bind de rede ($BIND) exige API_TOKEN. Reexecute scripts/setup_web.sh." >&2
  exit 1
fi

if [[ -z "$TOKEN" ]]; then
  echo "[AVISO] API_TOKEN não definido; a API responderá 503 até que um token seja configurado."
fi

# -------------------------------------------------------------
# Evita segunda instância (PID file)
# -------------------------------------------------------------
if [[ -f "$WEB_PID_FILE" ]]; then
  OLD_PID="$(cat "$WEB_PID_FILE" 2>/dev/null || true)"
  if is_our_process "$OLD_PID"; then
    echo "[INFO] serviço já em execução (PID $OLD_PID) em http://$BIND:$PORT"
    exit 0
  fi
  rm -f "$WEB_PID_FILE"
fi

# -------------------------------------------------------------
# Evita segunda instância (porta já respondendo)
# -------------------------------------------------------------
HOST="$(health_host "$BIND")"
if http_status "$HOST" "$PORT" >/dev/null 2>&1; then
  echo "[ERRO] a porta $PORT já está respondendo (possível instância iniciada fora destes scripts)" >&2
  exit 1
fi

# -------------------------------------------------------------
# Inicia o serviço
# -------------------------------------------------------------
(
  export API_TOKEN="$TOKEN" API_BIND="$BIND" API_PORT="$PORT"
  exec "$PYTHON" "$APP"
) </dev/null >>"$WEB_LOG" 2>&1 &
PID=$!
echo "$PID" > "$WEB_PID_FILE"
disown "$PID" 2>/dev/null || true

echo "[INFO] serviço iniciando (PID $PID) em http://$BIND:$PORT"
echo "[INFO] log: $WEB_LOG"

# -------------------------------------------------------------
# Aguarda responder
# -------------------------------------------------------------
for ((i = 0; i < 20; i++)); do
  STATUS="$(http_status "$HOST" "$PORT" || true)"
  if [[ -n "$STATUS" ]]; then
    echo "[OK] serviço respondendo (HTTP $STATUS) em http://$BIND:$PORT"
    exit 0
  fi
  if ! kill -0 "$PID" 2>/dev/null; then
    echo "[ERRO] o processo terminou logo após iniciar. Veja $WEB_LOG" >&2
    rm -f "$WEB_PID_FILE"
    exit 1
  fi
  sleep 0.5
done

echo "[AVISO] o serviço ainda não respondeu após 10s. Veja $WEB_LOG" >&2
exit 0
