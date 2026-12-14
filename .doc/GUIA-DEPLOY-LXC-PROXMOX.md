# Guia de Deploy em Container LXC (Proxmox VE)

O TemplateCraftZ oferece duas opções oficiais em **containers LXC** no Proxmox VE:

1. **Opção A (Mais rápida — 1 Container LXC All-in-One):** receita automatizada pronta em [`deploy/proxmox-lxc/`](../deploy/proxmox-lxc/) que cria e configura tudo em um único container (PostgreSQL local ou SQLite + Django 5.2 + Gunicorn + Nginx + `zabbix-agent2` opcional).
2. **Opção B (Staging/Produção — 2 Containers LXC):** separa a camada de aplicação (`templatecraftz`) do banco PostgreSQL dedicado (`tcz-postgres`).

---

## Opção A — Receita Automatizada em 1 Container LXC (All-in-One)

### A.1 Execução interativa no shell do host Proxmox VE (estilo Community Scripts)
```bash
bash -c "$(curl -fsSL https://raw.githubusercontent.com/ph7ti/TemplateCraftZ/main/deploy/proxmox-lxc/create-templatecraftz-lxc.sh)"
```

O script pergunta de forma guiada (sugerindo o próximo `CTID` livre e storages ativos):
- `CTID`, `Hostname`, `Storage`, `vCPUs` (`2`), `RAM` (`2048 MB`), `Disco` (`10 GB`)
- Rede (`dhcp` ou IP estático CIDR + gateway)
- Banco de dados:
  - **`postgresql` (padrão):** instala PostgreSQL local no próprio LXC (UTF-8, restrito a `127.0.0.1`)
  - **`sqlite`:** modo ultra-leve sem serviço de banco
  - **`external`:** conecta em um PostgreSQL externo (outro LXC ou servidor dedicado)
- Modo de autenticação (`enforced` gera usuário `admin` com senha aleatória segura; ou `dev_anonymous` para lab aberto)
- Instalação opcional do `zabbix-agent2` apontando para o seu Zabbix Server

Ao final, o script valida `GET /api/v1/health` e exibe a URL e credenciais geradas.

### A.2 Execução não-interativa (CI / automação)
```bash
NON_INTERACTIVE=1 \
CTID=240 \
HOSTNAME=templatecraftz \
STORAGE=local-lvm \
IP_CONFIG=192.168.0.240/24 \
GATEWAY=192.168.0.1 \
TCZ_DB_MODE=postgresql \
TCZ_AUTH_MODE=enforced \
bash deploy/proxmox-lxc/create-templatecraftz-lxc.sh
```

### A.3 Instalar dentro de um container LXC Debian 12/13 ou Ubuntu já existente
```bash
curl -fsSL https://raw.githubusercontent.com/ph7ti/TemplateCraftZ/main/deploy/proxmox-lxc/install-inside-lxc.sh | sudo bash
```

### A.4 Atualizar o container para a versão mais recente (`main`)
A partir do host Proxmox:
```bash
pct exec <CTID> -- /opt/templatecraftz/deploy/proxmox-lxc/update-templatecraftz-lxc.sh
```
Ou diretamente dentro do container:
```bash
/opt/templatecraftz/deploy/proxmox-lxc/update-templatecraftz-lxc.sh
```

---

## Opção B — Arquitetura Separada em 2 Containers LXC (App + PostgreSQL Dedicado)

| Container | Papel | Recursos sugeridos | Serviços |
|---|---|---|---|
| **App LXC (`templatecraftz`)** | Aplicação Web + API | 2 vCPU, 2 GB RAM, 10 GB | Python 3 + Django 5.2 + Gunicorn (`127.0.0.1:8000`) + Nginx (`:80` / `:443`) + `zabbix-agent2` |
| **DB LXC (`tcz-postgres`)** | Banco de Dados | 1 vCPU, 1 GB RAM, 8 GB | PostgreSQL 16/17 (UTF-8, `scram-sha-256` restrito ao IP do App LXC) + `zabbix-agent2` |

1. No **DB LXC**, configure `listen_addresses` para o IP interno, libere `host templatecraftz tcz_app <IP_APP_LXC>/32 scram-sha-256` em `pg_hba.conf` e crie o banco UTF-8:
   ```bash
   createdb -O tcz_app -E UTF8 -T template0 --lc-collate=C.UTF-8 --lc-ctype=C.UTF-8 templatecraftz
   ```
2. No **App LXC**, execute o instalador interno em modo `external`:
   ```bash
   TCZ_DB_MODE=external \
   TCZ_DB_HOST=<IP_DB_LXC> \
   TCZ_DB_USER=tcz_app \
   TCZ_DB_PASSWORD=<SENHA_DB> \
   bash deploy/proxmox-lxc/install-inside-lxc.sh
   ```

---

## Próximos passos pós-instalação (SSO e HTTPS)
- **Keycloak / OIDC:** descomente as variáveis `AUTH_OIDC_*` em `/opt/templatecraftz/.env`, adicione `http://<IP_OU_FQDN>/auth/oidc/callback` nos `Valid redirect URIs` do Client no Keycloak e rode `systemctl restart templatecraftz` (veja [GUIA-KEYCLOAK-E-AUTENTICACAO.md](./GUIA-KEYCLOAK-E-AUTENTICACAO.md)).
- **HTTPS (Produção):** configure TLS no Nginx (Let's Encrypt ou CA interna) e altere `COOKIE_SECURE=true` em `/opt/templatecraftz/.env`.
