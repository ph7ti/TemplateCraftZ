#!/usr/bin/env bash
set -euo pipefail

# =============================================================
# stop_web.sh — interrupção do serviço web Nexus
#
# Localiza e interrompe a instância em execução (via ~/.nexus_web.pid).
# É seguro para uso repetido: se o serviço já estiver parado (ou o PID
# estiver obsoleto), apenas informa e limpa o arquivo de PID.
# =============================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
WEB_CONFIG="$HOME/.nexus_web.env"
WEB_PID_FILE="$HOME/.nexus_web.pid"

if [[ -x "$PROJECT_DIR/.venv/bin/python" ]]; then
  PYTHON="$PROJECT_DIR/.venv/bin/python"
else
  PYTHON="$(command -v python3 || command -v python)"
fi

usage() {
  cat <<'EOF'
Uso: scripts/stop_web.sh [opções]

Interrompe o serviço web do Nexus.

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

# -------------------------------------------------------------
# Sem arquivo de PID
# -------------------------------------------------------------
if [[ ! -f "$WEB_PID_FILE" ]]; then
  # Tenta detectar uma instância iniciada fora destes scripts (via porta)
  if [[ -f "$WEB_CONFIG" ]]; then
    BIND="$(config_value API_BIND)"
    PORT="$(config_value API_PORT)"
    if [[ -n "$PORT" ]] && http_status "$(health_host "$BIND")" "$PORT" >/dev/null 2>&1; then
      echo "[ERRO] serviço respondendo em http://$BIND:$PORT, mas sem arquivo de PID." >&2
      echo "       Foi iniciado fora destes scripts; interrompa-o manualmente." >&2
      exit 1
    fi
  fi
  echo "[INFO] serviço não está em execução (nenhum arquivo de PID)."
  exit 0
fi

PID="$(cat "$WEB_PID_FILE" 2>/dev/null || true)"

# -------------------------------------------------------------
# PID inválido/obsoleto
# -------------------------------------------------------------
if [[ -z "$PID" || ! "$PID" =~ ^[0-9]+$ ]]; then
  rm -f "$WEB_PID_FILE"
  echo "[INFO] arquivo de PID inválido/obsoleto removido. Serviço não estava em execução."
  exit 0
fi

if ! is_our_process "$PID"; then
  rm -f "$WEB_PID_FILE"
  echo "[INFO] processo $PID não é o serviço web (PID obsoleto). Nada a interromper."
  exit 0
fi

# -------------------------------------------------------------
# Interrupção
# -------------------------------------------------------------
echo "[INFO] interrompendo serviço web (PID $PID)..."
kill "$PID" 2>/dev/null || true

for ((i = 0; i < 20; i++)); do
  if ! kill -0 "$PID" 2>/dev/null; then
    break
  fi
  sleep 0.25
done

if kill -0 "$PID" 2>/dev/null; then
  echo "[AVISO] processo não encerrou graciosamente; forçando (SIGKILL)..."
  kill -9 "$PID" 2>/dev/null || true
  sleep 0.5
fi

rm -f "$WEB_PID_FILE"

if kill -0 "$PID" 2>/dev/null; then
  echo "[ERRO] não foi possível encerrar o processo $PID" >&2
  exit 1
fi

echo "[OK] serviço interrompido (PID $PID)."
exit 0
