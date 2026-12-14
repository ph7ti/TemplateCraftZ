# TemplateCraftZ — Zabbix Template Studio

Aplicação web gráfica em **Python + Django 5.2 LTS** para capacitar times de monitoramento — **mesmo sem domínio avançado de templates Zabbix** — a criar, importar, validar e customizar templates compatíveis com **Zabbix 6.0 LTS, 6.4 e 7.0 LTS**.

## Principais Recursos

- **3 Modos Integrados e Sincronizados:**
  1. **Modo Bloco (estilo Node-RED / n8n):** canvas com zoom, pan, rolagem via mouse, enquadramento automático, nós arrastáveis, fios SVG Bézier e portas tipadas (`Recurso → Métrica → Condição/Alerta ← Macro` + `LLD`).
  2. **Modo Visual Guiado:** **Trigger Builder em Português Simples** (duração sustentada, extração de macro em 1 clique `{$}`, histerese, exclusão de janela de backup/workload, `manual_close`) e **Assistente Passo a Passo**.
  3. **Modo Avançado:** edição técnica direta + **Live Preview YAML/XML** e **Diff entre versões (`6.0 ↔ 6.4 ↔ 7.0`)**.
- **Padrões Anti-Fadiga prontos:** CPU sustentada, I/O de disco sustentado + LLD, Reboot inesperado (`6008`/`41`) vs. planejado (`1074`), API REST (HTTP + JSONPath), Equipamento SNMP (UPS/Sensor) e Certificado TLS.
- **Auditor Anti-Fadiga com Quick Fixes de 1 clique** + **Documentação Oficial Contextual** por versão.
- **Editor Visual completo de LLD** + 5 Presets LLD prontos em 1 clique.
- **Conector Zabbix JSON-RPC (Lab Proxmox / Homologação):** detecção de versão (`apiinfo.version`), **Dry-Run seguro (`configuration.importcompare`)** e publicação controlada com política de ambiente e Audit Log.
- **Produtividade:** Undo/Redo (`Ctrl+Z`/`Ctrl+Y`), duplicação de blocos, histórico de revisões com rollback em 1 clique e **Modo Escuro (Dark Mode)**.

## Como executar / Provisionar

### Opção 1 — Container LXC único no Proxmox VE (Receita automatizada)
No shell do nó Proxmox VE, execute o script interativo que cria o LXC Debian 12/13 (unprivileged), instala PostgreSQL local (ou SQLite/externo), Django 5.2 + Gunicorn + Nginx e valida o healthcheck automaticamente:

```bash
bash -c "$(curl -fsSL https://raw.githubusercontent.com/ph7ti/TemplateCraftZ/main/deploy/proxmox-lxc/create-templatecraftz-lxc.sh)"
```

> Veja todas as opções (modo não-interativo, SQLite, PostgreSQL externo ou 2 LXCs separados) em [`.doc/GUIA-DEPLOY-LXC-PROXMOX.md`](.doc/GUIA-DEPLOY-LXC-PROXMOX.md).

### Opção 2 — Docker Compose (App + PostgreSQL 16 + Keycloak opcional)
```bash
cp .env.example .env
docker compose up -d --build
# Com Keycloak local de lab:
docker compose --profile keycloak up -d --build
```

### Opção 3 — Desenvolvimento Local (Python + SQLite)
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

Abra `http://127.0.0.1:8000` (e o painel admin em `http://127.0.0.1:8000/admin/`).

## Estrutura do Repositório

```text
TemplateCraftZ/
├── core/                  # Domínio Zabbix 100% puro (IR, validador, codecs 6.0/6.4/7.0, linter, simulador, promoção, Zabbix API)
├── config/                # Configuração do projeto Django
├── studio/                # App Django (ORM, catálogo, revisões, audit log, auth enterprise, API REST v1)
├── frontend/              # Interface web (ES Modules nativos, CSS com Dark Mode)
├── deploy/proxmox-lxc/    # Receita automatizada de provisionamento e atualização em Container LXC (Proxmox VE)
├── .doc/                  # Documentação resumida e changelog
└── tests/                 # Suíte de testes unitários e de integração Django
```

## Documentação

- [Guia de Uso Completo](.doc/GUIA-DE-USO.md) — Como usar os 3 modos (Bloco, Visual Guiado e Avançado), Assistente Guiado, Simulador de Fadiga, Catálogo da Equipe, Promoção e Exportação Direta para o Zabbix.
- [Guia de Deploy em Container LXC (Proxmox VE)](.doc/GUIA-DEPLOY-LXC-PROXMOX.md) — Receita automatizada em 1 LXC (all-in-one) e arquitetura em 2 LXCs (App + PostgreSQL dedicado).
- [Guia de Configuração do Keycloak & Autenticação Enterprise](.doc/GUIA-KEYCLOAK-E-AUTENTICACAO.md) — Passo a passo de OIDC/Keycloak + RBAC, Usuário Local, LDAP/AD, Kerberos (SPNEGO) e SAML 2.0.
- [Arquitetura e Roadmap](.doc/ARQUITETURA-E-ROADMAP.md) e [Changelog](.doc/CHANGELOG.md).

## Testes

```bash
pytest -q
```
