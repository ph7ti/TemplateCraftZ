# Changelog — TemplateCraftZ

## [Receita LXC Único — Proxmox VE] — 2026-12-13

### Adicionado
- **Receita automatizada de provisionamento em 1 Container LXC (Proxmox VE)** em `deploy/proxmox-lxc/`:
  - `create-templatecraftz-lxc.sh`: script interativo (e modo `NON_INTERACTIVE=1`) para rodar no shell do Proxmox VE; sugere próximo `CTID`, lista storages ativos, localiza/baixa template Debian 12/13 automaticamente e cria LXC unprivileged com `nesting=1` e `onboot=1`.
  - `install-inside-lxc.sh`: instalador all-in-one suportando `TCZ_DB_MODE=postgresql` (local UTF-8), `sqlite` ou `external`, gerando segredos aleatórios (`chmod 600`), configurando Gunicorn (`systemd`), Nginx, `zabbix-agent2` opcional e validando `/api/v1/health`.
  - `update-templatecraftz-lxc.sh`: atualização em 1 comando (`git pull` + `pip` + `migrate` + `collectstatic` + `restart`).
- Testes automatizados em `tests/test_deploy_lxc_recipe.py` (sintaxe `bash -n`, permissões `+x`, ausência de segredos hardcoded e suporte aos 3 modos de banco) — suíte total em **89 testes passando**.
- `README.md` e `.doc/GUIA-DEPLOY-LXC-PROXMOX.md` atualizados com a opção de provisionamento em 1 LXC.

## [Staging LXC Proxmox] — 2026-12-10

### Adicionado
- [`.doc/GUIA-DEPLOY-LXC-PROXMOX.md`](./GUIA-DEPLOY-LXC-PROXMOX.md): guia de deploy em arquitetura de 2 containers LXC no Proxmox VE (App Django/Gunicorn/Nginx + PostgreSQL dedicado, com `zabbix-agent2`, `TEMPLATECRAFTZ_AUTH_MODE=enforced` e SSO Keycloak OIDC).
- Validação completa de Staging em LXC Debian 13 (Python 3.13 + PostgreSQL 17 + Nginx + Gunicorn + Keycloak OIDC PKCE `S256` + Zabbix 7.0.32 `importcompare` + 86/86 testes `pytest`).

## [Etapa 8 — Beta Completo] — 2026-11-29

### Adicionado
- **Pacote Anti-Fadiga em 1 Clique** (`core/linter.py`, `POST /api/v1/lint/harden-all`, botão no painel do Auditor e na tela de Promoção): aplica em lote todas as correções seguras (conversão de `last()` para janela sustentada, histerese, extração de macros `{$...}` e `opdata`) — ideal para templates importados de terceiros ou puxados direto do Zabbix.
- **Modo Bloco para Templates Grandes (40+ itens)** (`frontend/static/js/block_editor.js`):
  - **Soltar fio no vazio (estilo n8n):** abre menu rápido no cursor para criar e conectar alertas sustentados, `nodata`, itens dependentes ou métricas compatíveis do recurso.
  - **Busca rápida no canvas (`#block-search`):** destaca correspondências, atenua demais blocos e centraliza no resultado (`Enter` / `↓`).
  - **Minimapa interativo (`#block-minimap`):** visão panorâmica do grafo clicável e arrastável.
- **Catálogo Compartilhado da Equipe** (migração `0002`, `GET /api/v1/templates?q=&category=&tag=&favorite=1&status=`, `PATCH /api/v1/templates/<id>/catalog-meta`, `POST /api/v1/templates/<id>/clone`, botão **`Catálogo`** na topbar): busca, categorias, tags, favoritos (`★`), status de homologação (`draft`/`validated`/`approved`) e **clonagem em 1 clique** com novos UUIDv4.
- **Fluxo de Promoção `Lab → Homologação → Produção`** (`core/promotion.py`, `POST /api/v1/zabbix/promote-check`, botão **`Promover`** na topbar): Quality Gate automático bloqueando promoções sem `0` erros, nota mínima (`75` Homolog / `85` Prod), Dry-Run `importcompare`, justificativa/ticket em Produção e papel `publisher`/`admin`.
- Suíte de testes ampliada para **86 testes passando** (`tests/test_stage8_beta_usability_catalog_promotion.py`).

## [Etapa 7 — Beta Readiness] — 2026-11-29

### Adicionado
- **Simulador Visual de Fadiga de Triggers** (`core/simulator.py`, `/api/v1/triggers/scenarios`, `/api/v1/triggers/simulate`, botão **`Simular Fadiga`** no topbar e **`Simular`** no Inspetor de Trigger):
  - Simula qualquer trigger (resolvendo macros `{$...}`, histerese `recovery_expression` e janelas `time()`) em 6 cenários: *Pico curto (4 min)*, *Sobrecarga sustentada*, *Oscilação / Flapping*, *Janela de backup (01:00–05:00)*, *Reinicialização / Queda* e *Personalizado*.
  - Gráfico SVG interativo (modo claro e escuro) + comparativo automático contra uma trigger ingênua `last()` exibindo percentual de redução de ruído e linha do tempo de eventos.
  - Permite testar ajustes temporários de macros direto no simulador antes de alterar o template.
- **Bateria real de estresse validada em Zabbix 7.0.32** nos hosts dedicados Ubuntu 26.04 (`ubuntu-stress`) e Alpine 3.24 (`alpine-stress`): **0 itens `Not supported`**, pico curto de 45s ignorado (0 alertas), sobrecarga sustentada disparada (`eventid=72`) e recuperação automática por histerese (`eventid=73`) sem flapping.
- Suíte de testes ampliada para **82 testes passando** (`tests/test_stage7_simulator_and_linux_modern.py`).

### Corrigido
- **Receita Linux de Reinicialização (`core/catalog/wizard.py`, `core/catalog/block_catalog.py`):** módulo padrão `reboot` agora usa `system.uptime < {$SYSTEM.UPTIME.MIN}` (`manual_close`), eliminando erros de `Not supported` em Debian 12/Proxmox (`systemd-journald`), Ubuntu (`0640 syslog:adm`) e Alpine (`/var/log/messages`). Monitoramento de logs de crash (`log[{$SYSLOG.PATH},...]`) foi movido para módulo opcional `syslog_crash`.

## [Documentação Beta] — 2026-11-29

### Adicionado
- [`.doc/GUIA-DE-USO.md`](./GUIA-DE-USO.md): manual completo de operação do TemplateCraftZ cobrindo os 3 modos, Assistente Guiado, Puxar/Exportar direto para o Zabbix (`create`/`overwrite`/`versioned`), Dry-Run, Diff `6↔7`, Revisões e GitOps.
- [`.doc/GUIA-KEYCLOAK-E-AUTENTICACAO.md`](./GUIA-KEYCLOAK-E-AUTENTICACAO.md): passo a passo completo para configurar Keycloak (Realm, Client OIDC + PKCE `S256`, Protocol Mapper de roles para `userinfo`, RBAC), Usuário Local, LDAP/AD, Kerberos (SPNEGO) e SAML 2.0.

## [Etapa 6.1] — 2026-11-29

### Adicionado
- **Exportação direta para o Zabbix** no menu `Exportar ▾` e no modal Zabbix com 3 modos controlados (`publish_mode`):
  - **`create`:** cria novo template no Zabbix (retorna HTTP `409` se já existir).
  - **`overwrite`:** sobrescreve template existente reconciliando automaticamente UUIDs de template, itens, triggers e regras LLD com o servidor Zabbix.
  - **`versioned`:** cria nova versão (`v2`, `v3` ou sufixo customizado) com UUIDv4 novos sem alterar o template anterior.
- Validação end-to-end em infraestrutura real: hosts Linux Proxmox (`pve01`, `pve03`) e Windows (`PRODESK` com Zabbix Agent 2 7.0.32) coletando métricas reais no Zabbix 7.0.32 + autenticação OIDC/PKCE e mapeamento de roles RBAC validados contra **Keycloak** real.
- Suíte de testes ampliada para **73 testes passando**.

### Corrigido
- Corrigida chave nativa de percentual de memória Linux de `vm.memory.util` para `vm.memory.size[pused]` (validado em coleta real no `zabbix-agent2`) e aprimorado filtro LLD de filesystems Linux (`devpts|autofs|fuse.*`).

## [Etapa 6] — 2026-11-29

### Adicionado
- **Puxar Template direto do Zabbix** (`/api/v1/zabbix/templates` e `/api/v1/zabbix/pull` + busca/pull na UI): busca templates existentes no servidor Zabbix, exporta via `configuration.export`, clona opcionalmente com novo UUIDv4 `(Custom)` e abre automaticamente no **Modo Bloco** e no **Auditor Anti-Fadiga**.
- **Exportação GitOps** (`/api/v1/templates/:id/export-gitops`): salva YAML normalizado na pasta `gitops_templates/` com registro em `AuditLogEntry`.
- Auto-carregamento seguro do arquivo `.env` local em `config/settings.py` (sem sobrescrever variáveis de ambiente do sistema).
- Validação end-to-end contra servidor **Zabbix 7.0.32 real** (**28/28 dry-runs `importcompare` com 0 falhas** + publicação real via `configuration.import` confirmada) e suíte ampliada para **72 testes passando**.

### Corrigido
- **XML Zabbix 6.4/7.0 (`core/adapters/xml_codec.py`):** corrigida a tag filha dentro de `<template_groups>` para `<template_group>` (conforme validação do Zabbix 7.0 real).
- **UUIDv4 estrito (`core/ir.py`, `core/validator.py`):** `zabbix_uuid()` agora garante bits RFC-4122 UUIDv4 mesmo para UUIDs determinísticos de grupos, passando na validação `UUIDv4 is expected` do `configuration.import` real.

## [Etapa 5] — 2026-11-29

### Adicionado
- **Assistente Guiado Dinâmico alinhado à documentação oficial Zabbix 7.0** (`/api/v1/wizard/options`): exibe apenas módulos tecnicamente pertinentes ao sistema selecionado (Linux + Systemd Agent 2, Windows + Perf Counters EN + EventLog + Services, API REST/Web + Certificado TLS Agent 2, SNMP MIB-II + IF-MIB LLD, Custom/External/Trapper).
- **Autenticação Enterprise Plugável** (`/login/`, `/logout/`, `/api/v1/auth/me`) suportando os 4 métodos:
  1. **Usuário Local** (Django auth + tela de login com Dark Mode).
  2. **LDAP / Active Directory** (hook `django-auth-ldap`) e **Kerberos / SPNEGO** via proxy reverso confiável com allowlist de IPs (`AUTH_TRUSTED_PROXY_IPS`).
  3. **OIDC (Keycloak)** com Discovery + Authorization Code + PKCE `S256` (`/auth/oidc/login`, `/auth/oidc/callback`) e sincronização automática de roles/grupos.
  4. **SAML 2.0** (`/auth/saml/metadata`, `/auth/saml/login`, `/auth/saml/acs`).
- **RBAC por papel e ambiente** (`viewer`, `editor`, `publisher`, `admin`) ativo em `TEMPLATECRAFTZ_AUTH_MODE=enforced` (mantendo `dev_anonymous` para lab local).
- **Camadas de Hardening:** proteção anti-SSRF no conector Zabbix (bloqueio de metadata/link-local + allowlist `ZABBIX_ALLOWED_HOSTS`), headers de segurança HTTP (CSP, `nosniff`, `Referrer-Policy`, `Permissions-Policy`), cookies seguros e rate limiting em rotas sensíveis.
- **Deploy com PostgreSQL & Docker:** `Dockerfile` não-root, `docker-compose.yml` (App + PostgreSQL 16 + profile opcional `keycloak`), `.env.example` e `requirements-enterprise.txt`.
- Suíte de testes ampliada para **69 testes passando**.

## [Etapa 4] — 2026-11-29

### Adicionado
- **Assistente Guiado Passo a Passo (Wizard)** (`/api/v1/wizard/generate`): gera templates anti-fadiga completos em 3 perguntas simples (ativo, perfil de carga equilibrado/batch/crítico e módulos).
- **Undo / Redo** (`Ctrl+Z` / `Ctrl+Y` e botões na topbar) com histórico de até 40 alterações.
- **Duplicação de blocos em 1 clique** para Itens, Triggers, Macros e Regras LLD com geração automática de UUIDs e chaves/macros únicos.
- **Histórico Visual de Revisões & Rollback** (`/api/v1/templates/:id/revisions/:rev/restore`): restaura qualquer revisão anterior criando uma nova revisão incremental e registrando no `AuditLogEntry`.
- **Comparativo / Diff entre Versões Zabbix (`6.0 ↔ 6.4 ↔ 7.0`)** (`/api/v1/export/diff`) com destaque visual e resumo das diferenças de schema.
- Suíte de testes ampliada para **64 testes passando**.

### Alterado
- **Reorganização do repositório:** projeto movido da subpasta `zabbix-template-builder/` diretamente para a raiz `TemplateCraftZ/` e removidos arquivos legados do Flask (`backend/app.py`, `backend/__main__.py`).

## [Ajustes UX & Qualidade] — 2026-11-29

### Adicionado
- **Modo Escuro (Dark Mode)** com botão ícone (Lua/Sol) na topbar, detecção automática da preferência do sistema, persistência em `localStorage` e paleta otimizada para operação/NOC.
- Rolagem vertical/horizontal com a roda do mouse (`Ctrl+Scroll` para zoom) e botão **Enquadrar** no **Modo Bloco**.
- Indicadores visuais de amarração entre triggers e métricas (`🔗 <Métrica>` / `⚠ Sem métrica vinculada`) nos 3 modos e no inspetor, além de atualização automática das referências ao renomear a chave (`key_`) de um item.

### Corrigido
- Corrigido o arraste (pan) sobre `#block-nodes` no **Modo Bloco**, permitindo navegar livremente para ver blocos posicionados mais abaixo ou fora da área inicial.
- Corrigida a amarração de triggers no frontend e no `infer_guided_meta` para evitar falsos vínculos por prefixo (ex.: `system.cpu.util` vs. `system.cpu.util[,iowait]`) e suportar chaves complexas com `/`, `,`, colchetes e aspas (`vfs.fs.size[/,pused]`, `perf_counter_en`, `eventlog`).

## [Etapa 3] — 2026-11-29

### Adicionado
- **Conector Zabbix JSON-RPC multi-versão** (`core/integrations/zabbix_api.py`) com detecção automática de versão (`apiinfo.version`) e autenticação adaptada para **Zabbix 6.0 (`auth`)** e **Zabbix 6.4 / 7.0 (`Authorization: Bearer`)**.
- **Validação segura Dry-Run (`configuration.importcompare`)** e **Publicação controlada** via API (`/api/v1/zabbix/test-connection`, `/api/v1/zabbix/dry-run`, `/api/v1/zabbix/publish`) com perfis de ambiente (`/api/v1/environments`), bloqueio padrão para `prod`, confirmação explícita, tokens somente em env/sessão e registro completo em `AuditLogEntry`.
- **Editor Visual completo de Low-Level Discovery (LLD):** edição de filtros regex, protótipos de item e protótipos de trigger (com histerese), nós LLD no Modo Bloco e **5 Presets LLD de 1 clique** (`Discos & I/O Linux`, `Partições Linux`, `Volumes Windows`, `Serviços Windows` e `Interfaces SNMP`).
- **Modal `Zabbix Dry-Run`** na interface web pronto para conectar no ambiente de lab **Proxmox** ou homologação.
- Suíte de testes ampliada para **56 testes passando**.

## [Etapa 2] — 2026-11-29

### Adicionado
- **Os 3 Modos Integrados de Edição** sincronizados em tempo real sobre o mesmo Modelo Canônico IR:
  - **Modo Bloco (estilo Node-RED / n8n):** canvas interativo com zoom/pan, auto-layout, fios SVG Bézier, portas tipadas com validação visual de compatibilidade e adição guiada de métricas por recurso (`Linux`, `Windows`, `API REST`, `SNMP/IoT`, `Host Customizado`).
  - **Modo Visual Guiado:** **Trigger Builder em Português Simples** (sustentação por tempo, botão `{$}` para extrair macro em 1 clique, toggle de Histerese, toggle de janela de backup/workload, fechamento manual e resumo em linguagem humana) + editor passo a passo de Preprocessing.
  - **Modo Avançado:** edição técnica direta lado a lado com **Live Preview YAML/XML** para Zabbix `6.0`, `6.4` e `7.0`.
- **Auditor Anti-Fadiga com Quick Fixes de 1 clique** (`/api/v1/lint/quick-fix`): corrige automaticamente `last()` volátil, janelas curtas, falta de histerese, limiares fixos e macros não declaradas.
- **Painel de Documentação Oficial Contextual** (`/api/v1/docs`): explicações práticas, exemplos e links diretos para o manual oficial do Zabbix ajustados automaticamente para a versão selecionada (`6.0`, `6.4` ou `7.0`).
- Suíte de testes ampliada para **51 testes passando**.

## [Etapa 1] — 2026-11-29

### Adicionado
- Migração da aplicação para **Python + Django 5.2 LTS** (`config/`, `studio/`, `manage.py`) com modelos ORM (`ZabbixTemplate`, `TemplateRevision`, `AuditLogEntry`, `ZabbixEnvironmentProfile`) e suporte pronto a PostgreSQL.
- Pacote de domínio puro `core/` desacoplado do framework web, com **Modelo Canônico IR (`schema_version=1`)** preparado para os 3 modos de edição (`builder_meta` + `flow_layout`).
- Motor multi-versão de exportação e importação **YAML e XML** compatível com **Zabbix 6.0 LTS, 6.4 e 7.0 LTS** (UUIDs 32-hex oficiais, `groups` vs. `template_groups`, enums textuais, resolução automática de `/TEMPLATE/`, histerese, `manual_close`, `opdata`, `preprocessing`, `HTTP Agent`, `SNMP`, `Dependent Items` e `LLD`).
- **Auditor Anti-Fadiga & Compatibilidade** (`/api/v1/lint`) detectando erros de importação, incompatibilidades de versão e riscos de falsos positivos.
- **Receitas componíveis com opção `+ Mesclar`** (CPU sustentada, I/O de disco sustentado + LLD, Reboot inesperado vs. manutenção no Windows, API REST HTTP+JSONPath, SNMP UPS/Sensor e Certificado TLS).
- Modais de **Importação YAML/XML** e **Preview ao vivo** na interface web.
- Suíte de testes automatizados ampliada para **45 testes** (unitários, round-trip 6.0/6.4/7.0 e integração Django).

### Corrigido
- Validação de chaves Zabbix agora aceita sintaxe completa com colchetes, aspas, `perf_counter_en`, queries WMI, `eventlog` e macros `{$...}` / `{#...}`.
- Corrigida renderização de campos `<textarea>` no inspetor do frontend.
- Corrigida geração de UUIDs e estrutura de exportação YAML/XML para conformidade real com o importador do Zabbix 6.0+.

## [Planejamento] — 2026-11-29

### Adicionado
- Especificação dos **3 modos integrados de criação/customização**: **Modo Bloco** (estilo Node-RED/n8n/Scratch com blocos e portas tipadas), **Modo Visual (Guiado)** e **Modo Avançado (Expressão Direta)**.

### Alterado
- Aprovada a migração da camada web para **Python + Django** já na **Etapa 1** (mantendo o domínio `core/` 100% puro), preparando o caminho para ORM/PostgreSQL e autenticação enterprise.

## [Planejamento] — 2026-11-28

### Adicionado
- Estrutura de documentação versionável em `.doc/` (`README.md`, `ARQUITETURA-E-ROADMAP.md`, `CHANGELOG.md`).
- Definição de arquitetura modular multi-versão (Zabbix 6.0 LTS, 6.4 e 7.0 LTS), guardrails evolutivos e roadmap pragmático em 6 etapas.
- Estudo comparativo de stack (Python vs. Laravel) e definição da estratégia de autenticação enterprise (Local, LDAP/Kerberos, OIDC/Keycloak, SAML).

### Alterado
- Atualizado `.gitignore` para proteger documentação privada local (`.mydoc/`), ambientes virtuais (`.venv/`) e arquivos de segredos (`.env`).
