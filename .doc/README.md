# Documentação — TemplateCraftZ (Zabbix Template Builder)

Esta pasta (`.doc/`) contém o resumo versionado das decisões de arquitetura, roadmap e histórico de entregas do projeto.

## Documentos disponíveis

- [ARQUITETURA-E-ROADMAP.md](./ARQUITETURA-E-ROADMAP.md) — Visão geral da arquitetura, decisão de stack, guardrails para evolução sem quebras e roadmap em etapas.
- [CHANGELOG.md](./CHANGELOG.md) — Resumo cronológico do que foi criado e modificado no projeto.

## Status Atual

- **Etapa 1 concluída:** Migração para **Django 5.2 LTS** + núcleo puro `core/` + motor multi-versão (**Zabbix 6.0 / 6.4 / 7.0**) + importação/exportação YAML e XML + Auditor Anti-Fadiga + receitas componíveis.
- **Etapa 2 concluída:** **3 Modos Sincronizados** (**Modo Bloco** estilo Node-RED/n8n, **Modo Visual Guiado** com Trigger Builder em português simples e **Modo Avançado** com Live Preview YAML/XML), **Quick Fixes de 1 clique** no Auditor e **Documentação Oficial Integrada** por versão.
- **Etapa 3 concluída:** **Editor Visual completo de LLD** + 5 Presets LLD de 1 clique + **Conector Zabbix JSON-RPC** (`apiinfo.version`, **Dry-Run `configuration.importcompare`** e publicação controlada com perfis `lab`/`homolog`/`prod`).
- **Etapa 4 concluída:** Repositório reorganizado na raiz + **Assistente Guiado (Wizard)** + **Undo/Redo** + **Duplicação de blocos** + **Histórico de Revisões & Rollback** + **Comparativo/Diff `6.0 ↔ 6.4 ↔ 7.0`** + **Modo Escuro** (`64/64` testes passando).
- **Próxima etapa (Etapa 5):** **Persistência PostgreSQL + Autenticação Enterprise plugável** (Local, OIDC/Keycloak, LDAP/Kerberos, SAML) + **RBAC** + **Hardening & Docker** para preparação de Staging/Produção.

## Premissa do Projeto

Capacitar qualquer membro do time de monitoramento — **mesmo sem conhecimento profundo de sintaxe de templates Zabbix** — a criar, importar e customizar templates aderentes à operação real, reduzindo falsos positivos (CPU/I/O em workloads legítimos e reboots de manutenção) e facilitando o monitoramento de hosts não-tradicionais.
