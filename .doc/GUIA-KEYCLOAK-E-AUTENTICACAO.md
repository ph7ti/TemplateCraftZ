# Guia de Configuração — Keycloak (OIDC) e Autenticação Enterprise

O **TemplateCraftZ** possui autenticação plugável preparada para ambientes corporativos que se comunicam com servidores Zabbix de homologação e produção, suportando **4 mecanismos**:

1. **Usuário Local** (Django Auth — ideal para conta *break-glass* e lab).
2. **OIDC com Keycloak** *(Recomendado como Identity Broker central!)*.
3. **LDAP / Active Directory** e **Kerberos (SPNEGO)** via proxy reverso confiável.
4. **SAML 2.0**.

> **Dica de arquitetura:** se sua empresa usa Active Directory (LDAP/Kerberos) ou provedores SAML corporativos, configurar o **Keycloak como Identity Broker** permite centralizar toda a federação no Keycloak enquanto o TemplateCraftZ conversa apenas via **OIDC + PKCE `S256`**.

---

## 1. Matriz de Papéis (RBAC)

Quando `TEMPLATECRAFTZ_AUTH_MODE=enforced` está ativo, cada usuário autenticado recebe um ou mais papéis RBAC:

| Papel RBAC | Grupo/Role padrão mapeado | Permissões no TemplateCraftZ |
| --- | --- | --- |
| **`viewer`** | `viewer`, `tcz-viewer` | Visualizar templates, revisões, receitas, documentação, executar Auditor (`lint`), Diff `6↔7` e baixar YAML/XML. |
| **`editor`** | `editor`, `tcz-editor`, `monitoring-team` | Tudo de `viewer` + criar/editar/excluir templates, importar/puxar do Zabbix, restaurar revisões, rodar `dry-run` e publicar em ambientes `lab` e `homolog`. |
| **`publisher`** | `publisher`, `tcz-publisher`, `zabbix-publishers` | Tudo de `editor` + publicar em ambientes `prod` (quando `allow_direct_import=True` estiver liberado pelo admin). |
| **`admin`** | `admin`, `tcz-admin`, `zabbix-admins` | Acesso total, gestão de perfis de servidores Zabbix (`/api/v1/environments`), leitura do `/api/v1/audit` e Django Admin (`/admin/`). |

---

## 2. Configurando o Keycloak Passo a Passo (OIDC + PKCE + Roles)

### Passo 1 — Criar o Realm
1. Acesse o Admin Console do Keycloak (ex.: `http://<KEYCLOAK_IP>:8080`).
2. Clique no seletor de Realms no topo esquerdo → **Create Realm**.
3. Informe:
   - **Realm name:** `templatecraftz`
   - **Enabled:** `On`

### Passo 2 — Criar as Realm Roles (RBAC)
No menu **Realm roles → Create role**, crie as 4 roles:
- `tcz-admin`
- `tcz-publisher`
- `tcz-editor`
- `tcz-viewer`

*(Os nomes podem ser customizados via variáveis `AUTH_ROLE_*_GROUPS` no `.env`.)*

### Passo 3 — Criar o Client OIDC `templatecraftz`
1. Vá em **Clients → Create client**:
   - **Client type:** `OpenID Connect`
   - **Client ID:** `templatecraftz`
2. Em **Capability config**:
   - **Client authentication:** `On` *(gera um Client Secret)*
   - **Standard flow:** `On` *(Authorization Code)*
   - **Direct access grants:** `Off` em produção *(pode deixar `On` apenas em lab para testes via script)*
3. Em **Login settings**:
   - **Valid redirect URIs:**
     - `http://127.0.0.1:8000/auth/oidc/callback` *(dev/lab)*
     - `https://templatecraftz.empresa.local/auth/oidc/callback` *(staging/produção)*
   - **Web origins:** `+`
4. Em **Advanced → Advanced settings**:
   - **Proof Key for Code Exchange Code Challenge Method:** `S256`
5. Na aba **Credentials**, copie o **Client Secret** gerado.

### Passo 4 — Configurar o Protocol Mapper de Roles para o `userinfo`
O TemplateCraftZ lê `groups` e `realm_access.roles` retornados pelo `userinfo_endpoint` para sincronizar automaticamente as permissões RBAC a cada login:

1. No Client `templatecraftz`, abra a aba **Client scopes** → clique em **`templatecraftz-dedicated`**.
2. Clique em **Add mapper → By configuration → User Realm Role**.
3. Preencha:
   - **Name:** `realm-roles-userinfo`
   - **Multivalued:** `On`
   - **Token Claim Name:** `realm_access.roles`
   - **Add to ID token:** `On`
   - **Add to access token:** `On`
   - **Add to userinfo:** `On` *(essencial!)*
4. Salve.

### Passo 5 — Criar Usuários e Atribuir Roles
1. Em **Users → Add user**, crie os usuários (ou conecte seu **User Federation → LDAP / Kerberos** no Keycloak).
2. Defina uma senha na aba **Credentials** (desative *Temporary* para testes).
3. Na aba **Role mapping → Assign role**, atribua `tcz-admin`, `tcz-editor`, `tcz-publisher` ou `tcz-viewer`.

### Passo 6 — Configurar o `.env` do TemplateCraftZ

```dotenv
# Ative a autenticação obrigatória
TEMPLATECRAFTZ_AUTH_MODE=enforced

# Usuário local (mantenha true como conta break-glass ou false para SSO exclusivo)
AUTH_LOCAL_ENABLED=true

# Keycloak OIDC
AUTH_OIDC_ENABLED=true
AUTH_OIDC_DISPLAY_NAME=Keycloak SSO
AUTH_OIDC_ISSUER_URL=http://<KEYCLOAK_IP>:8080/realms/templatecraftz
AUTH_OIDC_CLIENT_ID=templatecraftz
AUTH_OIDC_CLIENT_SECRET=<COLE_O_CLIENT_SECRET_AQUI>
AUTH_OIDC_SCOPES=openid profile email

# Mapeamento de grupos/roles para RBAC
AUTH_DEFAULT_ROLE=viewer
AUTH_ROLE_ADMIN_GROUPS=admin,tcz-admin,zabbix-admins
AUTH_ROLE_PUBLISHER_GROUPS=publisher,tcz-publisher,zabbix-publishers
AUTH_ROLE_EDITOR_GROUPS=editor,tcz-editor,monitoring-team
AUTH_ROLE_VIEWER_GROUPS=viewer,tcz-viewer
```

Reinicie a aplicação e acesse `/login/` (ou `/` que redirecionará automaticamente): o botão **Keycloak SSO** aparecerá pronto para uso.

---

## 3. Outros Provedores Suportados

### 3.1 Usuário Local (Break-Glass / Lab)
Crie um superusuário administrativo local:
```bash
python manage.py createsuperuser
```
Ele poderá fazer login em `/login/` e gerenciar grupos/usuários em `/admin/`.

### 3.2 LDAP / Active Directory Direto
1. Instale `django-auth-ldap` (veja [`requirements-enterprise.txt`](../requirements-enterprise.txt)).
2. Configure no `.env`:
   ```dotenv
   AUTH_LDAP_ENABLED=true
   AUTH_LDAP_SERVER_URI=ldaps://ad.empresa.local:636
   AUTH_LDAP_BIND_DN=cn=svc_templatecraftz,ou=ServiceAccounts,dc=empresa,dc=local
   AUTH_LDAP_BIND_PASSWORD=<SENHA_DO_SERVICO>
   AUTH_LDAP_USER_SEARCH_BASE=ou=Users,dc=empresa,dc=local
   AUTH_LDAP_USER_FILTER=(sAMAccountName=%(user)s)
   ```

### 3.3 Kerberos / SPNEGO (via Proxy Reverso Confiável)
Para evitar expor keytabs dentro do processo da aplicação web, termine SPNEGO no **Nginx/Apache (`mod_auth_gssapi`)** (ou no próprio Keycloak) e repasse `REMOTE_USER` apenas a partir do IP confiável do proxy:

```dotenv
AUTH_KERBEROS_ENABLED=true
AUTH_TRUSTED_PROXY_IPS=127.0.0.1,10.0.0.10
AUTH_TRUSTED_PROXY_HEADER=HTTP_REMOTE_USER
```
> Requisições com `REMOTE_USER` vindas de qualquer IP fora de `AUTH_TRUSTED_PROXY_IPS` são automaticamente ignoradas.

### 3.4 SAML 2.0 Direto
1. Habilite no `.env`:
   ```dotenv
   AUTH_SAML_ENABLED=true
   AUTH_SAML_DISPLAY_NAME=SSO Corporativo (SAML 2.0)
   AUTH_SAML_SP_ENTITY_ID=https://templatecraftz.empresa.local/auth/saml/metadata
   AUTH_SAML_IDP_ENTITY_ID=https://idp.empresa.local/metadata
   AUTH_SAML_IDP_SSO_URL=https://idp.empresa.local/sso/saml
   AUTH_SAML_IDP_CERT=<CERTIFICADO_X509_PEM_DO_IDP>
   ```
2. Importe o XML de metadados do Service Provider disponível em **`/auth/saml/metadata`** no seu IdP.
3. Para validação criptográfica direta de asserções SAML em `/auth/saml/acs`, instale `python3-saml` (`requirements-enterprise.txt`) — ou federe o IdP SAML através do **Keycloak Identity Broker**.

---

## 4. Checklist de Segurança para Staging / Produção

- [ ] Definir `DJANGO_DEBUG=false`, `DJANGO_SECRET_KEY` forte e `COOKIE_SECURE=true` atrás de HTTPS/TLS.
- [ ] Configurar `DB_ENGINE=postgres` apontando para PostgreSQL.
- [ ] Ativar `TEMPLATECRAFTZ_AUTH_MODE=enforced`.
- [ ] Configurar `ZABBIX_ALLOWED_HOSTS` com a lista explícita de servidores Zabbix permitidos (anti-SSRF).
- [ ] Armazenar tokens da API do Zabbix exclusivamente em variáveis de ambiente / cofre (`secret_env_var`) — nunca em texto puro no banco.
- [ ] Manter `allow_direct_import=False` no perfil `prod` até validação completa em homologação.
