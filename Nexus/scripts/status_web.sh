#!/usr/bin/env bash
set -euo pipefail

# =============================================================
# status_web.sh — verificação de status do serviço web Nexus
#
# Informa se o serviço está configurado, em execução e respondendo,
# além do host/porta configurados.
#
# Exit codes:
#   0 = em execução e respondendo
#   1 = configurado mas parado (ou estado parcial)
#   2 = não configurado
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
Uso: scripts/status_web.sh [opções]

Verifica o status do serviço web do Nexus.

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
# Configuração
# -------------------------------------------------------------
if [[ ! -f "$WEB_CONFIG" ]]; then
  echo "[INFO] Serviço web Nexus — não configurado"
  echo "       Execute scripts/setup_web.sh para configurar."
  exit 2
fi

BIND="$(config_value API_BIND)"
PORT="$(config_value API_PORT)"
TOKEN="$(config_value API_TOKEN)"

echo "[INFO] Serviço web Nexus"
echo "       configurado : sim ($WEB_CONFIG)"
echo "       bind        : ${BIND:-'(ausente)'}"
echo "       porta       : ${PORT:-'(ausente)'}"
if [[ -n "$TOKEN" ]]; then
  echo "       token       : ${TOKEN:0:8}... (definido)"
else
  echo "       token       : (não definido)"
fi

# -------------------------------------------------------------
# Processo em execução?
# -------------------------------------------------------------
RUNNING=0
PID=""
if [[ -f "$WEB_PID_FILE" ]]; then
  PID="$(cat "$WEB_PID_FILE" 2>/dev/null || true)"
  if is_our_process "$PID"; then
    RUNNING=1
  fi
fi

# -------------------------------------------------------------
# Respondendo?
# -------------------------------------------------------------
RESPONDING=0
STATUS_CODE=""
if [[ -n "$PORT" ]]; then
  STATUS_CODE="$(http_status "$(health_host "${BIND:-127.0.0.1}")" "$PORT" || true)"
  if [[ -n "$STATUS_CODE" ]]; then
    RESPONDING=1
  fi
fi

if [[ $RUNNING -eq 1 ]]; then
  echo "       processo    : em execução (PID $PID)"
else
  echo "       processo    : parado"
fi

if [[ $RESPONDING -eq 1 ]]; then
  echo "       respondendo : sim (HTTP $STATUS_CODE)"
else
  echo "       respondendo : não"
fi

echo ""

if [[ $RUNNING -eq 1 && $RESPONDING -eq 1 ]]; then
  echo "[OK] serviço em execução e respondendo em http://$BIND:$PORT"
  exit 0
elif [[ $RUNNING -eq 1 && $RESPONDING -eq 0 ]]; then
  echo "[AVISO] processo em execução (PID $PID), mas não responde em http://$BIND:$PORT"
  exit 1
elif [[ $RUNNING -eq 0 && $RESPONDING -eq 1 ]]; then
  echo "[AVISO] serviço respondendo em http://$BIND:$PORT, mas sem processo rastreado (iniciado fora destes scripts)"
  exit 1
else
  echo "[INFO] serviço parado."
  exit 1
fi
