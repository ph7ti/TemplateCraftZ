#!/usr/bin/env bash
set -euo pipefail

# =============================================================
# setup_web.sh — instalação/configuração do serviço web Nexus
#
# Define o endereço de bind (localhost ou LAN), a porta e o token
# de autenticação, gravando tudo em ~/.nexus_web.env (permissão 0600).
#
# O serviço (web/app.py) lê essas variáveis do ambiente via
# load_api_config(); o start_web.sh exporta o conteúdo deste arquivo
# antes de iniciar a aplicação.
# =============================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
APP="$PROJECT_DIR/web/app.py"
WEB_CONFIG="$HOME/.nexus_web.env"
TOKEN_SCRIPT="$SCRIPT_DIR/generate_token.py"

if [[ -x "$PROJECT_DIR/.venv/bin/python" ]]; then
  PYTHON="$PROJECT_DIR/.venv/bin/python"
else
  PYTHON="$(command -v python3 || command -v python)"
fi

usage() {
  cat <<'EOF'
Uso: scripts/setup_web.sh [opções]

Configura o serviço web do Nexus (bind, porta e token).

Opções:
  --bind <host>        Endereço de bind. Ex.: 127.0.0.1 (localhost) ou
                       0.0.0.0 (acessível pela LAN).
  --port <porta>       Porta de execução (1-65535; padrão 5000).
  --token <token>      Token de autenticação (se omitido, gera um novo).
  --generate-token     Força a geração de um novo token (descarta o existente).
  --non-interactive    Não faz perguntas (usa padrões quando a opção não é dada).
  -h, --help           Exibe esta ajuda.

Sem opções e em um terminal interativo, o script pergunta os valores.
A configuração é gravada em ~/.nexus_web.env (chmod 600).
EOF
}

# -------------------------------------------------------------
# Helpers
# -------------------------------------------------------------
config_value() {
  local key="$1" line=""
  line="$(grep -E "^${key}=" "$WEB_CONFIG" 2>/dev/null | tail -n1 || true)"
  printf '%s\n' "${line#*=}"
}

generate_token() {
  "$PYTHON" "$TOKEN_SCRIPT"
}

is_loopback() {
  case "$1" in
    localhost|127.*|::1) return 0 ;;
    *) return 1 ;;
  esac
}

validate_port() {
  [[ "$1" =~ ^[0-9]+$ ]] && (( $1 >= 1 && $1 <= 65535 ))
}

validate_token() {
  [[ -n "$1" ]] && [[ ! "$1" =~ [[:space:]] ]] && [[ "$1" != *"="* ]]
}

# -------------------------------------------------------------
# Flags
# -------------------------------------------------------------
BIND=""
PORT=""
TOKEN=""
FORCE_TOKEN=0
NON_INTERACTIVE=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --bind) BIND="${2:-}"; shift 2 ;;
    --port) PORT="${2:-}"; shift 2 ;;
    --token) TOKEN="${2:-}"; shift 2 ;;
    --generate-token) FORCE_TOKEN=1; shift ;;
    --non-interactive) NON_INTERACTIVE=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "[ERRO] opção desconhecida: $1" >&2; usage >&2; exit 2 ;;
  esac
done

if [[ ! -f "$APP" ]]; then
  echo "[ERRO] aplicação não encontrada: $APP" >&2
  exit 1
fi

# -------------------------------------------------------------
# Bind
# -------------------------------------------------------------
if [[ -z "$BIND" ]]; then
  if [[ $NON_INTERACTIVE -eq 1 ]] || [[ ! -t 0 ]]; then
    BIND="127.0.0.1"
  else
    echo "Onde o serviço deve ficar acessível?"
    echo "  1) Apenas localhost (127.0.0.1) — padrão"
    echo "  2) Rede local / LAN (0.0.0.0)"
    echo "  3) Endereço/host personalizado"
    read -r -p "Escolha [1-3]: " choice
    case "${choice:-1}" in
      1) BIND="127.0.0.1" ;;
      2) BIND="0.0.0.0" ;;
      3) read -r -p "Host/IP: " BIND ;;
      *) echo "[ERRO] escolha inválida" >&2; exit 1 ;;
    esac
  fi
fi

if [[ -z "$BIND" || "$BIND" == *" "* ]]; then
  echo "[ERRO] bind inválido: '$BIND'" >&2
  exit 1
fi

# -------------------------------------------------------------
# Porta
# -------------------------------------------------------------
if [[ -z "$PORT" ]]; then
  if [[ $NON_INTERACTIVE -eq 1 ]] || [[ ! -t 0 ]]; then
    PORT="5000"
  else
    read -r -p "Porta de execução [5000]: " PORT
    PORT="${PORT:-5000}"
  fi
fi

if ! validate_port "$PORT"; then
  echo "[ERRO] porta inválida: '$PORT' (deve ser um inteiro entre 1 e 65535)" >&2
  exit 1
fi

# -------------------------------------------------------------
# Token
# -------------------------------------------------------------
if [[ $FORCE_TOKEN -eq 1 ]]; then
  TOKEN="$(generate_token)"
  TOKEN_NOTE="novo token gerado"
elif [[ -n "$TOKEN" ]]; then
  TOKEN_NOTE="token informado"
elif [[ -n "$(config_value API_TOKEN)" ]]; then
  TOKEN="$(config_value API_TOKEN)"
  TOKEN_NOTE="token existente mantido"
else
  TOKEN="$(generate_token)"
  TOKEN_NOTE="novo token gerado"
fi

if ! validate_token "$TOKEN"; then
  echo "[ERRO] token inválido (vazio, com espaços ou com '=')" >&2
  exit 1
fi

# -------------------------------------------------------------
# Segurança: bind de rede exige token
# -------------------------------------------------------------
if ! is_loopback "$BIND" && [[ -z "$TOKEN" ]]; then
  echo "[ERRO] bind de rede ($BIND) exige um token de autenticação" >&2
  exit 1
fi

# -------------------------------------------------------------
# Grava a configuração (atômico + 0600)
# -------------------------------------------------------------
TMP_FILE="$(mktemp "$WEB_CONFIG.XXXXXX")"
{
  echo "API_TOKEN=$TOKEN"
  echo "API_BIND=$BIND"
  echo "API_PORT=$PORT"
} > "$TMP_FILE"
chmod 600 "$TMP_FILE"
mv "$TMP_FILE" "$WEB_CONFIG"

echo "[OK] Configuração salva em $WEB_CONFIG"
echo "    bind  : $BIND"
echo "    porta : $PORT"
echo "    token : ($TOKEN_NOTE)"
if [[ "$TOKEN_NOTE" != "token existente mantido" ]]; then
  echo "           $TOKEN"
fi

if ! is_loopback "$BIND"; then
  echo ""
  echo "[AVISO] O serviço ficará acessível pela rede. Garanta que o token"
  echo "        acima seja mantido em segredo e enviado no header"
  echo "        'Authorization: Bearer <token>'."
fi

echo ""
echo "Próximos passos:"
echo "  iniciar : scripts/start_web.sh"
echo "  status  : scripts/status_web.sh"
echo "  parar   : scripts/stop_web.sh"
