#!/usr/bin/env bash
# ==============================================================================
# TemplateCraftZ — Receita de Provisionamento em 1 Container LXC (Proxmox VE)
#
# Execute diretamente no shell do nó Proxmox VE:
#   bash create-templatecraftz-lxc.sh
#
# Ou em modo não-interativo (CI / automação):
#   NON_INTERACTIVE=1 CTID=240 IP_CONFIG=192.168.0.240/24 GATEWAY=192.168.0.1 \
#   STORAGE=local-lvm bash create-templatecraftz-lxc.sh
# ==============================================================================
set -euo pipefail

log()  { echo -e "\033[1;34m[TemplateCraftZ LXC]\033[0m $*"; }
ok()   { echo -e "\033[1;32m[OK]\033[0m $*"; }
warn() { echo -e "\033[1;33m[AVISO]\033[0m $*"; }
die()  { echo -e "\033[1;31m[ERRO]\033[0m $*" >&2; exit 1; }

command -v pct >/dev/null 2>&1 || die "Este script deve ser executado em um host Proxmox VE (comando 'pct' não encontrado)."
command -v pvesm >/dev/null 2>&1 || die "Comando 'pvesm' não encontrado."
[[ "$(id -u)" -eq 0 ]] || die "Execute como root no host Proxmox VE."

NON_INTERACTIVE="${NON_INTERACTIVE:-0}"
TCZ_REPO_URL="${TCZ_REPO_URL:-https://github.com/ph7ti/TemplateCraftZ.git}"
TCZ_BRANCH="${TCZ_BRANCH:-main}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

prompt() {
  local var_name="$1"
  local label="$2"
  local default_val="$3"
  local current_val="${!var_name:-}"
  if [[ -n "${current_val}" || "${NON_INTERACTIVE}" == "1" ]]; then
    printf -v "${var_name}" '%s' "${current_val:-${default_val}}"
    return
  fi
  local answer=""
  read -r -p "${label} [${default_val}]: " answer
  printf -v "${var_name}" '%s' "${answer:-${default_val}}"
}

echo ""
echo "=================================================================="
echo "  TemplateCraftZ — Provisionamento em Container LXC (Proxmox VE)"
echo "=================================================================="

# 1. Sugerir próximo CTID livre e storages ativos com suporte a rootdir
NEXT_ID="$(pvesh get /cluster/nextid 2>/dev/null || echo 235)"
DEFAULT_STORAGE="$(pvesm status -content rootdir 2>/dev/null | awk 'NR>1 && $3=="active" {print $1; exit}')"
DEFAULT_STORAGE="${DEFAULT_STORAGE:-local-lvm}"
DEFAULT_GW="$(ip route show default 2>/dev/null | awk '/default/ {print $3; exit}')"

if [[ "${NON_INTERACTIVE}" != "1" ]]; then
  echo ""
  log "Storages disponíveis para containers LXC:"
  pvesm status -content rootdir 2>/dev/null || pvesm status
  echo ""
fi

prompt CTID         "ID do container (CTID)"                          "${NEXT_ID}"
prompt HOSTNAME     "Hostname do container"                           "templatecraftz"
prompt STORAGE      "Storage para disco raiz"                         "${DEFAULT_STORAGE}"
prompt CORES        "vCPUs (cores)"                                   "2"
prompt MEMORY       "Memória RAM (MB)"                                "2048"
prompt DISK_GB      "Tamanho do disco (GB)"                           "10"
prompt BRIDGE       "Bridge de rede"                                  "vmbr0"
prompt IP_CONFIG    "IP (use 'dhcp' ou CIDR ex.: 192.168.0.235/24)"   "dhcp"

GATEWAY="${GATEWAY:-}"
if [[ "${IP_CONFIG}" != "dhcp" ]]; then
  prompt GATEWAY    "Gateway IPv4"                                    "${DEFAULT_GW:-192.168.0.1}"
fi
prompt DNS_SERVERS  "Servidores DNS"                                  "1.1.1.1 ${DEFAULT_GW:-192.168.0.1}"
prompt TCZ_DB_MODE  "Banco de dados (postgresql | sqlite | external)" "postgresql"
prompt TCZ_AUTH_MODE "Modo de autenticação (enforced | dev_anonymous)" "enforced"

TCZ_ZABBIX_AGENT="${TCZ_ZABBIX_AGENT:-false}"
TCZ_ZABBIX_SERVER="${TCZ_ZABBIX_SERVER:-}"
if [[ "${NON_INTERACTIVE}" != "1" ]]; then
  read -r -p "Instalar Zabbix Agent 2 dentro do LXC? (s/N) [N]: " ans_zbx
  if [[ "${ans_zbx,,}" == "s" || "${ans_zbx,,}" == "y" ]]; then
    TCZ_ZABBIX_AGENT="true"
    prompt TCZ_ZABBIX_SERVER "IP/Hostname do Zabbix Server" ""
  fi
fi

if pct status "${CTID}" >/dev/null 2>&1; then
  die "Já existe um container LXC com CTID=${CTID}. Escolha outro ID."
fi

# 2. Localizar ou baixar template Debian 12/13 no storage 'local'
TEMPLATE_STORAGE="${TEMPLATE_STORAGE:-local}"
TEMPLATE_VOL="$(pveam list "${TEMPLATE_STORAGE}" 2>/dev/null | awk '/debian-1[23]-standard.*amd64\.tar\./ {print $1}' | sort -V | tail -n 1 || true)"

if [[ -z "${TEMPLATE_VOL}" ]]; then
  log "Nenhum template Debian 12/13 encontrado em '${TEMPLATE_STORAGE}'. Atualizando catálogo pveam..."
  pveam update >/dev/null
  CANDIDATE="$(pveam available -section system | awk '/debian-1[23]-standard.*amd64\.tar\./ {print $2}' | sort -V | tail -n 1 || true)"
  [[ -n "${CANDIDATE}" ]] || die "Não foi possível localizar um template Debian 12/13 no pveam."
  log "Baixando template ${CANDIDATE} para '${TEMPLATE_STORAGE}'..."
  pveam download "${TEMPLATE_STORAGE}" "${CANDIDATE}"
  TEMPLATE_VOL="${TEMPLATE_STORAGE}:vztmpl/${CANDIDATE}"
fi
ok "Template LXC selecionado: ${TEMPLATE_VOL}"

# 3. Montar string de rede e criar container LXC unprivileged
if [[ "${IP_CONFIG}" == "dhcp" ]]; then
  NET0="name=eth0,bridge=${BRIDGE},ip=dhcp,type=veth"
  PUBLIC_HOST=""
else
  NET0="name=eth0,bridge=${BRIDGE},gw=${GATEWAY},ip=${IP_CONFIG},type=veth"
  PUBLIC_HOST="${IP_CONFIG%%/*}"
fi

log "Criando container LXC ${CTID} (${HOSTNAME}) em '${STORAGE}'..."
pct create "${CTID}" "${TEMPLATE_VOL}" \
  --hostname "${HOSTNAME}" \
  --cores "${CORES}" \
  --memory "${MEMORY}" \
  --swap 512 \
  --rootfs "${STORAGE}:${DISK_GB}" \
  --net0 "${NET0}" \
  --nameserver "${DNS_SERVERS}" \
  --unprivileged 1 \
  --features "nesting=1" \
  --onboot 1

log "Iniciando container LXC ${CTID}..."
pct start "${CTID}"

log "Aguardando rede do container inicializar..."
for _ in $(seq 1 20); do
  if pct exec "${CTID}" -- ip -4 addr show eth0 2>/dev/null | grep -q "inet "; then
    break
  fi
  sleep 1
done

# 4. Copiar ou baixar o instalador interno e executá-lo dentro do LXC
INSTALLER_LOCAL="${SCRIPT_DIR}/install-inside-lxc.sh"
if [[ -f "${INSTALLER_LOCAL}" ]]; then
  pct push "${CTID}" "${INSTALLER_LOCAL}" /tmp/install-inside-lxc.sh --perms 0755
else
  RAW_URL="https://raw.githubusercontent.com/ph7ti/TemplateCraftZ/${TCZ_BRANCH}/deploy/proxmox-lxc/install-inside-lxc.sh"
  log "Baixando instalador interno de ${RAW_URL}..."
  pct exec "${CTID}" -- bash -c "apt-get update -qq && apt-get install -y -qq curl ca-certificates && curl -fsSL '${RAW_URL}' -o /tmp/install-inside-lxc.sh && chmod +x /tmp/install-inside-lxc.sh"
fi

log "Executando instalação completa do TemplateCraftZ dentro do CT ${CTID}..."
pct exec "${CTID}" -- env \
  TCZ_REPO_URL="${TCZ_REPO_URL}" \
  TCZ_BRANCH="${TCZ_BRANCH}" \
  TCZ_DB_MODE="${TCZ_DB_MODE}" \
  TCZ_AUTH_MODE="${TCZ_AUTH_MODE}" \
  TCZ_PUBLIC_HOST="${PUBLIC_HOST}" \
  TCZ_ZABBIX_AGENT="${TCZ_ZABBIX_AGENT}" \
  TCZ_ZABBIX_SERVER="${TCZ_ZABBIX_SERVER}" \
  /tmp/install-inside-lxc.sh

pct exec "${CTID}" -- rm -f /tmp/install-inside-lxc.sh
ok "Container LXC ${CTID} (${HOSTNAME}) provisionado e pronto para uso!"
