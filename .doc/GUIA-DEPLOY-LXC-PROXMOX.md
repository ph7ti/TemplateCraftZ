# Guia de Deploy em Containers LXC (Proxmox VE)

Este guia descreve a arquitetura recomendada de **Staging / Produção leve** em containers LXC no Proxmox VE, separando a camada de aplicação do banco de dados PostgreSQL.

## 1. Arquitetura Recomendada (2 LXCs)

| Container | Papel | Recursos sugeridos | Serviços |
|---|---|---|---|
| **App LXC (`templatecraftz`)** | Aplicação Web + API | 2 vCPU, 2 GB RAM, 10 GB | Python 3 + Django 5.2 + Gunicorn (`127.0.0.1:8000`) + Nginx (`:80` / `:443`) + `zabbix-agent2` |
| **DB LXC (`tcz-postgres`)** | Banco de Dados | 1 vCPU, 1 GB RAM, 8 GB | PostgreSQL 16/17 (UTF-8, `scram-sha-256` restrito ao IP do App LXC) + `zabbix-agent2` |

> **Dica:** use containers **unprivileged** com `nesting=1` e `onboot=1`, em storage ZFS ou LVM-Thin com folga.

---

## 2. Banco de Dados (DB LXC)
1. Instale `postgresql` e configure `listen_addresses` para escutar apenas em `127.0.0.1` e no IP interno do container DB.
2. Em `pg_hba.conf`, libere acesso **somente** para o IP `/32` do container da aplicação usando `scram-sha-256`:
   ```text
   host templatecraftz tcz_app <IP_APP_LXC>/32 scram-sha-256
   ```
3. Crie a role `tcz_app` com senha forte e o banco em UTF-8:
   ```bash
   createdb -O tcz_app -E UTF8 -T template0 --lc-collate=C.UTF-8 --lc-ctype=C.UTF-8 templatecraftz
   ```

---

## 3. Aplicação (App LXC)
1. Instale `python3`, `python3-venv`, `git`, `nginx`, `postgresql-client` e `zabbix-agent2`.
2. Crie o usuário de sistema não-root `tcz` e clone o repositório em `/opt/templatecraftz`.
3. Crie o virtualenv e instale `requirements-enterprise.txt`:
   ```bash
   python3 -m venv /opt/templatecraftz/.venv
   /opt/templatecraftz/.venv/bin/pip install -r /opt/templatecraftz/requirements-enterprise.txt
   ```
4. Crie `/opt/templatecraftz/.env` (`chmod 600`, dono `tcz:tcz`) com base em `.env.example`:
   - `DJANGO_DEBUG=false`
   - `DJANGO_SECRET_KEY=<chave-aleatoria-50-chars>`
   - `DB_ENGINE=postgresql`, `DB_HOST=<IP_DB_LXC>`, `DB_NAME=templatecraftz`, `DB_USER=tcz_app`, `DB_PASSWORD=<senha>`
   - `TEMPLATECRAFTZ_AUTH_MODE=enforced`
   - Variáveis `AUTH_OIDC_*` apontando para o Keycloak e `ZABBIX_LAB_TOKEN` (nunca gravado no banco).
5. Aplique migrações e gere estáticos:
   ```bash
   .venv/bin/python manage.py migrate --noinput
   .venv/bin/python manage.py collectstatic --noinput
   ```
6. Suba o serviço `systemd` (`templatecraftz.service` com Gunicorn `--bind 127.0.0.1:8000 --workers 3`) e configure o Nginx servindo `/static/` de `/opt/templatecraftz/staticfiles/` e fazendo proxy reverso para `http://127.0.0.1:8000`.
7. No Keycloak, adicione `http://<IP_OU_FQDN>/auth/oidc/callback` nos `Valid redirect URIs` do Client `templatecraftz`.

---

## 4. Rotina de Atualização (Deploy contínuo)
```bash
pct exec <CTID_APP> -- su -s /bin/bash tcz -c '
  cd /opt/templatecraftz &&
  git pull --ff-only &&
  .venv/bin/pip install -q -r requirements-enterprise.txt &&
  .venv/bin/python manage.py migrate --noinput &&
  .venv/bin/python manage.py collectstatic --noinput -v 0
'
pct exec <CTID_APP> -- systemctl restart templatecraftz
```

> **Produção:** adicione TLS/HTTPS no Nginx (Let's Encrypt ou CA interna) e defina `COOKIE_SECURE=true` no `.env`.
