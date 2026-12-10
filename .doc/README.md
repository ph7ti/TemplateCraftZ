# Documentação — TemplateCraftZ (Zabbix Template Builder)

Esta pasta (`.doc/`) contém o resumo versionado das decisões de arquitetura, roadmap e histórico de entregas do projeto.

## Documentos disponíveis

- [GUIA-DE-USO.md](./GUIA-DE-USO.md) — Manual completo de uso do app (os 3 modos, Assistente Guiado, Auditor Anti-Fadiga, Dry-Run, Puxar/Exportar direto para o Zabbix e GitOps).
- [GUIA-KEYCLOAK-E-AUTENTICACAO.md](./GUIA-KEYCLOAK-E-AUTENTICACAO.md) — Passo a passo para configurar Keycloak (OIDC + PKCE + RBAC), Local, LDAP/AD, Kerberos e SAML 2.0.
- [GUIA-DEPLOY-LXC-PROXMOX.md](./GUIA-DEPLOY-LXC-PROXMOX.md) — Guia de provisionamento em 2 containers LXC no Proxmox VE (App Django/Gunicorn/Nginx + PostgreSQL dedicado).
- [ARQUITETURA-E-ROADMAP.md](./ARQUITETURA-E-ROADMAP.md) — Visão geral da arquitetura, decisão de stack, guardrails para evolução sem quebras e roadmap em etapas.
- [CHANGELOG.md](./CHANGELOG.md) — Resumo cronológico do que foi criado e modificado no projeto.

## Status Atual

- **Etapa 1 concluída:** Migração para **Django 5.2 LTS** + núcleo puro `core/` + motor multi-versão (**Zabbix 6.0 / 6.4 / 7.0**) + importação/exportação YAML e XML + Auditor Anti-Fadiga + receitas componíveis.
- **Etapa 2 concluída:** **3 Modos Sincronizados** (**Modo Bloco** estilo Node-RED/n8n, **Modo Visual Guiado** com Trigger Builder em português simples e **Modo Avançado** com Live Preview YAML/XML), **Quick Fixes de 1 clique** no Auditor e **Documentação Oficial Integrada** por versão.
- **Etapa 3 concluída:** **Editor Visual completo de LLD** + 5 Presets LLD de 1 clique + **Conector Zabbix JSON-RPC** (`apiinfo.version`, **Dry-Run `configuration.importcompare`** e publicação controlada com perfis `lab`/`homolog`/`prod`).
- **Etapa 4 concluída:** Repositório reorganizado na raiz + **Assistente Guiado Dinâmico (baseado na doc oficial Zabbix 7.0)** + **Undo/Redo** + **Duplicação de blocos** + **Histórico de Revisões & Rollback** + **Comparativo/Diff `6.0 ↔ 6.4 ↔ 7.0`** + **Modo Escuro**.
- **Etapa 5 concluída:** **Autenticação Enterprise plugável** (Local, LDAP/AD, Kerberos SPNEGO trusted-proxy, OIDC/Keycloak PKCE e SAML 2.0) + **RBAC** (`viewer`/`editor`/`publisher`/`admin`) + **Hardening** (anti-SSRF, CSP/headers, rate limit) + **Docker & PostgreSQL 16**.
- **Etapa 6 concluída:** Validado em servidor **Zabbix 7.0.32 real** (**28/28 dry-runs sem erros** + publicação real confirmada), correções reais de XML `<template_group>` e UUIDv4 RFC-4122, **Puxar Template direto do Zabbix** (`configuration.export`) e **Exportação GitOps** (`72/72` testes passando).
- **Etapa 7 concluída:** **Simulador Visual de Fadiga de Triggers** (gráfico SVG + comparativo vs `last()` + override temporário de macros), correção Linux moderna (`system.uptime` sem depender de `/var/log/syslog`) e bateria real de estresse validada em Ubuntu 26.04 e Alpine 3.24 (`82/82` testes).
- **Etapa 8 concluída (Beta Completo):** **Pacote Anti-Fadiga em 1 clique** (`harden-all`), **Modo Bloco avançado** (soltar fio no vazio, busca no canvas e minimapa), **Catálogo Compartilhado da Equipe** (tags, favoritos, status e clonagem em 1 clique) e **Fluxo de Promoção `Lab → Homologação → Produção`** com Quality Gate (`86/86` testes).
- **Staging LXC Proxmox provisionado:** Arquitetura dedicada em 2 LXCs Debian 13 (App Django/Gunicorn/Nginx + PostgreSQL 17 dedicado) com `TEMPLATECRAFTZ_AUTH_MODE=enforced`, Keycloak OIDC/PKCE e monitoramento via `zabbix-agent2` validados ponta a ponta.

## Premissa do Projeto

Capacitar qualquer membro do time de monitoramento — **mesmo sem conhecimento profundo de sintaxe de templates Zabbix** — a criar, importar e customizar templates aderentes à operação real, reduzindo falsos positivos (CPU/I/O em workloads legítimos e reboots de manutenção) e facilitando o monitoramento de hosts não-tradicionais.
