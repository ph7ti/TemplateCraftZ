#!/usr/bin/env bash
# ==============================================================================
# TemplateCraftZ — Instalador interno para Container LXC (Debian 12/13 / Ubuntu)
#
# Pode ser chamado automaticamente por `create-templatecraftz-lxc.sh` a partir
# do host Proxmox VE OU executado diretamente dentro de um LXC Debian/Ubuntu.
#
# Modos de banco suportados (TCZ_DB_MODE):
#   - postgresql (padrão): instala PostgreSQL local no mesmo LXC (all-in-one)
#   - sqlite             : usa SQLite em /opt/templatecraftz/db.sqlite3 (ultra-leve)
#   - external           : conecta em PostgreSQL externo (informe TCZ_DB_HOST/USER/PASSWORD)
# ==============================================================================
set -euo pipefail

export DEBIAN_FRONTEND=noninteractive
export LANG=C.UTF-8
export LC_ALL=C.UTF-8

TCZ_REPO_URL="${TCZ_REPO_URL:-https://github.com/ph7ti/TemplateCraftZ.git}"
TCZ_BRANCH="${TCZ_BRANCH:-main}"
TCZ_DIR="${TCZ_DIR:-/opt/templatecraftz}"
TCZ_USER="${TCZ_USER:-tcz}"

TCZ_DB_MODE="${TCZ_DB_MODE:-postgresql}"          # postgresql | sqlite | external
TCZ_DB_NAME="${TCZ_DB_NAME:-templatecraftz}"
TCZ_DB_USER="${TCZ_DB_USER:-tcz_app}"
TCZ_DB_PASSWORD="${TCZ_DB_PASSWORD:-}"
TCZ_DB_HOST="${TCZ_DB_HOST:-127.0.0.1}"
TCZ_DB_PORT="${TCZ_DB_PORT:-5432}"

TCZ_AUTH_MODE="${TCZ_AUTH_MODE:-enforced}"        # enforced | dev_anonymous
TCZ_ADMIN_USER="${TCZ_ADMIN_USER:-admin}"
TCZ_ADMIN_PASSWORD="${TCZ_ADMIN_PASSWORD:-}"
TCZ_PUBLIC_HOST="${TCZ_PUBLIC_HOST:-}"            # IP ou FQDN opcional (detectado automaticamente se vazio)
TCZ_COOKIE_SECURE="${TCZ_COOKIE_SECURE:-false}"   # mude para true ao ativar HTTPS

TCZ_ZABBIX_AGENT="${TCZ_ZABBIX_AGENT:-false}"     # true | false
TCZ_ZABBIX_SERVER="${TCZ_ZABBIX_SERVER:-}"

log()  { echo -e "\033[1;34m[TemplateCraftZ]\033[0m $*"; }
ok()   { echo -e "\033[1;32m[OK]\033[0m $*"; }
warn() { echo -e "\033[1;33m[AVISO]\033[0m $*"; }
die()  { echo -e "\033[1;31m[ERRO]\033[0m $*" >&2; exit 1; }

if [[ "$(id -u)" -ne 0 ]]; then
  die "Execute este script como root dentro do container LXC."
fi

gen_secret() {
  local n="${1:-32}"
  python3 -c "import secrets; print(secrets.token_urlsafe(${n}).replace('-', 'a').replace('_', 'b')[:${n}])"
}

log "1/7 — Instalando dependências base do sistema..."
apt-get update -qq
PKGS=(python3 python3-venv python3-pip git nginx curl ca-certificates openssl)
if [[ "${TCZ_DB_MODE}" == "postgresql" ]]; then
  PKGS+=(postgresql postgresql-contrib postgresql-client)
elif [[ "${TCZ_DB_MODE}" == "external" ]]; then
  PKGS+=(postgresql-client)
fi
if [[ "${TCZ_ZABBIX_AGENT}" == "true" ]]; then
  PKGS+=(zabbix-agent2)
fi
apt-get install -y -qq "${PKGS[@]}"

DJANGO_SECRET="$(gen_secret 50)"
if [[ -z "${TCZ_DB_PASSWORD}" && "${TCZ_DB_MODE}" == "postgresql" ]]; then
  TCZ_DB_PASSWORD="$(gen_secret 24)"
fi
if [[ -z "${TCZ_ADMIN_PASSWORD}" && "${TCZ_AUTH_MODE}" == "enforced" ]]; then
  TCZ_ADMIN_PASSWORD="$(gen_secret 16)"
fi

DETECTED_IP="$(hostname -I 2>/dev/null | awk '{print $1}' || true)"
ALLOWED_HOSTS_LIST="localhost,127.0.0.1,$(hostname -s 2>/dev/null || echo templatecraftz)"
if [[ -n "${DETECTED_IP}" ]]; then
  ALLOWED_HOSTS_LIST="${DETECTED_IP},${ALLOWED_HOSTS_LIST}"
fi
if [[ -n "${TCZ_PUBLIC_HOST}" && "${ALLOWED_HOSTS_LIST}" != *"${TCZ_PUBLIC_HOST}"* ]]; then
  ALLOWED_HOSTS_LIST="${TCZ_PUBLIC_HOST},${ALLOWED_HOSTS_LIST}"
fi

if [[ "${TCZ_DB_MODE}" == "postgresql" ]]; then
  log "2/7 — Configurando PostgreSQL local (UTF-8, somente localhost)..."
  systemctl enable --now postgresql
  su - postgres -c "psql -v ON_ERROR_STOP=1" <<SQL
DO \$\$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '${TCZ_DB_USER}') THEN
    CREATE ROLE ${TCZ_DB_USER} WITH LOGIN PASSWORD '${TCZ_DB_PASSWORD}';
  ELSE
    ALTER ROLE ${TCZ_DB_USER} WITH PASSWORD '${TCZ_DB_PASSWORD}';
  END IF;
END
\$\$;
SQL
  su - postgres -c "psql -tc \"SELECT 1 FROM pg_database WHERE datname = '${TCZ_DB_NAME}'\" | grep -q 1 || createdb -O ${TCZ_DB_USER} -E UTF8 -T template0 --lc-collate=C.UTF-8 --lc-ctype=C.UTF-8 ${TCZ_DB_NAME}"
  ok "PostgreSQL local pronto (db=${TCZ_DB_NAME}, user=${TCZ_DB_USER})."
else
  log "2/7 — Banco configurado em modo '${TCZ_DB_MODE}'."
fi

log "3/7 — Preparando usuário '${TCZ_USER}' e código em ${TCZ_DIR}..."
id -u "${TCZ_USER}" >/dev/null 2>&1 || useradd --system --home-dir "${TCZ_DIR}" --shell /usr/sbin/nologin "${TCZ_USER}"

if [[ ! -d "${TCZ_DIR}/.git" ]]; then
  rm -rf "${TCZ_DIR}"
  git clone --depth 1 --branch "${TCZ_BRANCH}" "${TCZ_REPO_URL}" "${TCZ_DIR}"
else
  git -C "${TCZ_DIR}" fetch --depth 1 origin "${TCZ_BRANCH}"
  git -C "${TCZ_DIR}" checkout "${TCZ_BRANCH}"
  git -C "${TCZ_DIR}" pull --ff-only origin "${TCZ_BRANCH}"
fi

log "4/7 — Criando virtualenv Python e instalando dependências..."
python3 -m venv "${TCZ_DIR}/.venv"
"${TCZ_DIR}/.venv/bin/pip" install --quiet --upgrade pip
"${TCZ_DIR}/.venv/bin/pip" install --quiet -r "${TCZ_DIR}/requirements-enterprise.txt"

log "5/7 — Gerando ${TCZ_DIR}/.env (permissão 600) e executando migrações..."
DB_ENV_BLOCK="DB_ENGINE=sqlite"
if [[ "${TCZ_DB_MODE}" == "postgresql" || "${TCZ_DB_MODE}" == "external" ]]; then
  DB_ENV_BLOCK="DB_ENGINE=postgresql
DB_NAME=${TCZ_DB_NAME}
DB_USER=${TCZ_DB_USER}
DB_PASSWORD=${TCZ_DB_PASSWORD}
DB_HOST=${TCZ_DB_HOST}
DB_PORT=${TCZ_DB_PORT}"
fi

cat > "${TCZ_DIR}/.env" <<ENVEOF
# TemplateCraftZ — Configuração do Container LXC (chmod 600, nunca versionar)
DJANGO_SECRET_KEY=${DJANGO_SECRET}
DJANGO_DEBUG=false
DJANGO_ALLOWED_HOSTS=${ALLOWED_HOSTS_LIST}
COOKIE_SECURE=${TCZ_COOKIE_SECURE}

${DB_ENV_BLOCK}

TEMPLATECRAFTZ_AUTH_MODE=${TCZ_AUTH_MODE}

# Opcional — Habilite SSO Keycloak / OIDC editando abaixo e reiniciando o serviço:
# AUTH_OIDC_ENABLED=true
# AUTH_OIDC_DISPLAY_NAME=Keycloak Corporativo
# AUTH_OIDC_ISSUER_URL=https://keycloak.suaempresa.local/realms/templatecraftz
# AUTH_OIDC_CLIENT_ID=templatecraftz
# AUTH_OIDC_CLIENT_SECRET=TROQUE_PELO_SECRET_DO_CLIENT
# AUTH_OIDC_REDIRECT_URI=http://${TCZ_PUBLIC_HOST:-${DETECTED_IP:-localhost}}/auth/oidc/callback
# AUTH_OIDC_SCOPES=openid profile email

# Opcional — Token de API do Zabbix referenciado pelos perfis de ambiente (nunca salvo no banco):
# ZABBIX_LAB_TOKEN=SEU_API_TOKEN_ZABBIX
ENVEOF

mkdir -p "${TCZ_DIR}/gitops_templates" "${TCZ_DIR}/staticfiles"
chown -R "${TCZ_USER}:${TCZ_USER}" "${TCZ_DIR}"
chmod 600 "${TCZ_DIR}/.env"

su -s /bin/bash "${TCZ_USER}" -c "
set -e
cd '${TCZ_DIR}'
.venv/bin/python manage.py check
.venv/bin/python manage.py migrate --noinput
.venv/bin/python manage.py collectstatic --noinput -v 0
"

if [[ "${TCZ_AUTH_MODE}" == "enforced" ]]; then
  su -s /bin/bash "${TCZ_USER}" -c "
set -e
cd '${TCZ_DIR}'
TCZ_SEED_USER='${TCZ_ADMIN_USER}' TCZ_SEED_PASS='${TCZ_ADMIN_PASSWORD}' .venv/bin/python manage.py shell <<'PYEOF'
import os
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group

for grp in ['tcz-viewer', 'tcz-editor', 'tcz-publisher', 'tcz-admin']:
    Group.objects.get_or_create(name=grp)

User = get_user_model()
u, _ = User.objects.get_or_create(
    username=os.environ['TCZ_SEED_USER'],
    defaults={'email': 'admin@templatecraftz.local', 'is_staff': True, 'is_superuser': True},
)
u.set_password(os.environ['TCZ_SEED_PASS'])
u.is_staff = True
u.is_superuser = True
u.save()
print('ADMIN_USER_READY')
PYEOF
"
fi

log "6/7 — Configurando serviço systemd (Gunicorn) e Nginx reverse proxy..."
cat > /etc/systemd/system/templatecraftz.service <<SVCEOF
[Unit]
Description=TemplateCraftZ Gunicorn WSGI Service
After=network.target$( [[ "${TCZ_DB_MODE}" == "postgresql" ]] && echo " postgresql.service" )

[Service]
Type=simple
User=${TCZ_USER}
Group=${TCZ_USER}
WorkingDirectory=${TCZ_DIR}
EnvironmentFile=${TCZ_DIR}/.env
ExecStart=${TCZ_DIR}/.venv/bin/gunicorn config.wsgi:application --bind 127.0.0.1:8000 --workers 3 --timeout 60 --access-logfile - --error-logfile -
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
SVCEOF

systemctl daemon-reload
systemctl enable --now templatecraftz
systemctl restart templatecraftz

cat > /etc/nginx/sites-available/templatecraftz <<NGXEOF
server {
    listen 80 default_server;
    server_name _;

    client_max_body_size 10M;

    location /static/ {
        alias ${TCZ_DIR}/staticfiles/;
        expires 1h;
        add_header Cache-Control "public";
    }

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_read_timeout 65s;
    }
}
NGXEOF

rm -f /etc/nginx/sites-enabled/default
ln -sf /etc/nginx/sites-available/templatecraftz /etc/nginx/sites-enabled/templatecraftz
nginx -t
systemctl enable --now nginx
systemctl restart nginx

if [[ "${TCZ_ZABBIX_AGENT}" == "true" && -n "${TCZ_ZABBIX_SERVER}" ]]; then
  log "Configurando zabbix-agent2 apontando para ${TCZ_ZABBIX_SERVER}..."
  sed -i "s/^Server=.*/Server=${TCZ_ZABBIX_SERVER}/" /etc/zabbix/zabbix_agent2.conf
  sed -i "s/^ServerActive=.*/ServerActive=${TCZ_ZABBIX_SERVER}/" /etc/zabbix/zabbix_agent2.conf
  sed -i "s/^Hostname=.*/Hostname=$(hostname -s)/" /etc/zabbix/zabbix_agent2.conf
  systemctl enable --now zabbix-agent2
  systemctl restart zabbix-agent2
fi

log "7/7 — Verificando saúde da aplicação..."
sleep 2
HEALTH="$(curl -fsS http://127.0.0.1/api/v1/health || true)"
if [[ "${HEALTH}" != *'"ok": true'* ]]; then
  journalctl -u templatecraftz -n 30 --no-pager >&2 || true
  die "Healthcheck falhou. Verifique os logs acima."
fi

ACCESS_URL="http://${TCZ_PUBLIC_HOST:-${DETECTED_IP:-127.0.0.1}}"
echo ""
echo "=================================================================="
ok "TemplateCraftZ instalado e rodando com sucesso!"
echo "=================================================================="
echo "  URL de acesso : ${ACCESS_URL}"
echo "  Modo de banco : ${TCZ_DB_MODE}"
echo "  Modo de auth  : ${TCZ_AUTH_MODE}"
if [[ "${TCZ_AUTH_MODE}" == "enforced" ]]; then
  echo "  Usuário admin : ${TCZ_ADMIN_USER}"
  echo "  Senha inicial : ${TCZ_ADMIN_PASSWORD}"
  echo "  (Altere a senha após o primeiro login ou configure Keycloak em ${TCZ_DIR}/.env)"
fi
echo "  Configuração  : ${TCZ_DIR}/.env"
echo "  Serviço       : systemctl status templatecraftz nginx"
echo "  Atualizar     : ${TCZ_DIR}/deploy/proxmox-lxc/update-templatecraftz-lxc.sh"
echo "=================================================================="
