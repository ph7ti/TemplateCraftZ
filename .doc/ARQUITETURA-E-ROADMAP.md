# Arquitetura e Roadmap — Resumo Executivo

## 1. Stack e Estratégia de Autenticação

- **Stack Aprovada:** **Python + Django** desde a Etapa 1, com núcleo de domínio Zabbix (`core/`) 100% puro e desacoplado.
- **Persistência:** SQLite no desenvolvimento/lab com transição transparente via Django ORM/migrations para PostgreSQL em staging/produção.
- **Autenticação Enterprise planejada (Etapa 5):** arquitetura plugável (`AuthProvider`) suportando **Usuário Local**, **OIDC (Keycloak)**, **LDAP/Kerberos** e **SAML 2.0**, com recomendação de usar o **Keycloak como Identity Broker** para centralizar AD/LDAP, Kerberos e SAML com menor superfície de manutenção.

## 1.1 Os 3 Modos Integrados de Edição

Todo template pode ser construído e customizado em **3 modos sincronizados** sobre o mesmo Modelo Canônico Interno (IR):
1. **Modo Bloco (Fluxo visual estilo Node-RED / n8n / Scratch):** conecta blocos tipados (`Recurso` → `Métrica` → `Transformação` → `Condição/Janela` → `Alerta` + `Macros`), filtrando automaticamente opções válidas e impedindo conexões incompatíveis.
2. **Modo Visual (Guiado):** formulários e assistentes em linguagem humana para não-especialistas.
3. **Modo Avançado (Expressão Direta):** edição direta de chaves, expressões Zabbix, LLD, preprocessing e YAML/XML (6.0 / 6.4 / 7.0).

## 2. Guardrails Imprescindíveis Desde o Início

Para entregar valor prático rapidamente sem precisar reescrever o sistema nas etapas de produção:
1. **Domínio puro (`core/`)** isolado de HTTP e persistência.
2. **Modelo Canônico Versionado (`schema_version`)** compatível com **Zabbix 6.0 LTS, 6.4 e 7.0 LTS**, armazenando `builder_meta` para edição visual em linguagem humana.
3. **Repositório abstrato (`TemplateRepository`)** para migrar de JSON local para PostgreSQL sem alterar a lógica de negócio.
4. **Contexto de identidade (`RequestContext` / `Principal`)** preparado para plugar autenticação e RBAC.
5. **Perfis de ambiente (`lab`, `homolog`, `prod`) + `SecretStore`** com proteção extra e dry-run obrigatório antes de qualquer escrita em produção.
6. **API REST versionada (`/api/v1/...`)** para permitir evolução independente da interface.
7. **Audit Log desacoplado** registrando alterações, validações e publicações.

## 3. Roadmap Pragmático

| Etapa | Foco Principal | Entregas-Chave |
| --- | --- | --- |
| **Etapa 1** | Fundação Django + Motor Multi-Versão | Migração para Django + `core/` puro, correção dos bugs atuais, Modelo Canônico IR (`builder_meta` + `flow_layout`), exportação/importação YAML e XML compatível com Zabbix 6.0, 6.4 e 7.0. |
| **Etapa 2** | Os 3 Modos + Receitas Anti-Fadiga | **Modo Bloco** (fluxo visual estilo Node-RED/n8n/Scratch), **Modo Visual Guiado** e **Modo Avançado**, Receitas Componíveis (CPU sustentada, I/O sustentado, Reboot inesperado vs. manutenção, HTTP/SNMP/TLS/Scripts), Auditor Anti-Fadiga com Quick Fixes e Documentação Oficial contextual. |
| **Etapa 3** | LLD, Preprocessing e Lab Proxmox | Editor visual de LLD e Preprocessing, integração com Zabbix de Lab (Proxmox) usando `configuration.importcompare` (dry-run) e validação end-to-end. |
| **Etapa 4** | Evolução de Interface (UX/UI) | Abas, busca, duplicação, Undo/Redo, Live Preview YAML/XML com comparativo entre versões e modo assistente guiado. |
| **Etapa 5** | Persistência, Auth & Hardening | PostgreSQL, Local + OIDC/Keycloak + LDAP/Kerberos + SAML, RBAC, Audit Log, cofre de segredos, proteção anti-SSRF e Docker. |
| **Etapa 6** | Staging, Produção e Integrações | Promoção controlada Lab → Staging → Produção, `importcompare` obrigatório e integrações com Git/ecossistema do time. |
