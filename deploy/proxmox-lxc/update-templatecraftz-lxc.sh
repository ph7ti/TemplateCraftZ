#!/usr/bin/env bash
# ==============================================================================
# TemplateCraftZ — Atualização rápida do Container LXC
#
# Uso dentro do container LXC:
#   /opt/templatecraftz/deploy/proxmox-lxc/update-templatecraftz-lxc.sh
#
# Ou a partir do host Proxmox VE passando o CTID:
#   bash update-templatecraftz-lxc.sh <CTID>
# ==============================================================================
set -euo pipefail

TCZ_DIR="${TCZ_DIR:-/opt/templatecraftz}"
TCZ_USER="${TCZ_USER:-tcz}"

# Se rodado no host Proxmox com CTID como 1º argumento, delega via pct exec
if [[ $# -ge 1 && -x "$(command -v pct || true)" ]]; then
  CTID="$1"
  echo "[TemplateCraftZ] Atualizando CT ${CTID} via pct exec..."
  exec pct exec "${CTID}" -- "${TCZ_DIR}/deploy/proxmox-lxc/update-templatecraftz-lxc.sh"
fi

if [[ "$(id -u)" -ne 0 ]]; then
  echo "[ERRO] Execute como root." >&2
  exit 1
fi

echo "[TemplateCraftZ] Baixando última versão do Git..."
su -s /bin/bash "${TCZ_USER}" -c "
set -e
cd '${TCZ_DIR}'
git pull --ff-only
.venv/bin/pip install --quiet -r requirements-enterprise.txt
.venv/bin/python manage.py check
.venv/bin/python manage.py migrate --noinput
.venv/bin/python manage.py collectstatic --noinput -v 0
"

echo "[TemplateCraftZ] Reiniciando serviço templatecraftz..."
systemctl restart templatecraftz
sleep 2
curl -fsS http://127.0.0.1/api/v1/health && echo ""
echo "[OK] TemplateCraftZ atualizado com sucesso!"
