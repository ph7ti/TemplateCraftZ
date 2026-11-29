# Guia de Uso — TemplateCraftZ (Zabbix Template Studio)

Este guia explica, de forma prática e sem jargões desnecessários, como usar o **TemplateCraftZ** no dia a dia do time de monitoramento para criar, importar, auditar e publicar templates compatíveis com **Zabbix 6.0 LTS, 6.4 e 7.0 LTS**.

---

## 1. Como Subir a Aplicação

### Opção A — Local (Desenvolvimento / Lab)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

Acesse `http://127.0.0.1:8000` (e o painel administrativo Django em `http://127.0.0.1:8000/admin/`).

> Por padrão, o arquivo `.env` na raiz (baseado em [`.env.example`](../.env.example)) é carregado automaticamente ao iniciar o servidor. Em modo `TEMPLATECRAFTZ_AUTH_MODE=dev_anonymous`, o acesso local é direto sem tela de login; em modo `enforced`, o login (Local, Keycloak/OIDC, LDAP/Kerberos ou SAML) passa a ser obrigatório.

### Opção B — Docker Compose (PostgreSQL 16 + Gunicorn)

```bash
cp .env.example .env
# Edite o .env com as senhas, hosts permitidos e provedor de autenticação
docker compose up -d --build
```

Para subir também um Keycloak de testes local junto com o app:

```bash
docker compose --profile keycloak up -d --build
```

---

## 2. Os 3 Modos de Edição (Sempre Sincronizados)

Na barra superior, você pode alternar a qualquer momento entre **3 modos** que editam exatamente o mesmo template:

| Modo | Ideal para | O que oferece |
| --- | --- | --- |
| **1. Modo Bloco** | Entender visualmente como tudo se conecta (estilo Node-RED / n8n) | Blocos arrastáveis com **portas tipadas** (`Recurso → Métrica → Alerta ← Macro` + `LLD`). Arraste da porta direita até uma porta esquerda verde para conectar; clique no fio para desconectar. Use a roda do mouse ou arraste o fundo para navegar, `Ctrl+Scroll` para zoom e **`Enquadrar`** para ver tudo. |
| **2. Visual Guiado** | Criar e ajustar regras sem decorar sintaxe Zabbix | Lista filtrável com busca + **Trigger Builder em Português Simples** (duração sustentada, histerese, janela de backup/workload e botão **`{$}`** para transformar valores em Macro com 1 clique). |
| **3. Avançado** | Analistas experientes e revisão final | Edição direta de chaves, expressões Zabbix e **Live Preview YAML/XML** em tempo real. |

---

## 3. Fluxos Comuns do Dia a Dia

### Fluxo A — Criar um template anti-fadiga do zero (em < 1 minuto)
1. Clique em **`Assistente`** na barra superior.
2. Escolha o sistema que deseja monitorar (**Linux**, **Windows**, **API REST/Web**, **Equipamento SNMP** ou **Ativo Customizado**).
   - Os módulos recomendados mudam automaticamente conforme o sistema escolhido, embasados nos templates oficiais do Zabbix 7.0.
3. Escolha o perfil de carga:
   - **Equilibrado:** alerta após `30m` sustentados + histerese.
   - **Workload pesado / Batch / ETL:** alerta após `2h` e ignora automaticamente a janela `01:00–05:00`.
   - **Crítico / Tempo real:** alerta após `15m` sustentados.
4. Dê um nome, escolha a versão do Zabbix (`7.0 LTS`, `6.4` ou `6.0 LTS`) e clique em **`Gerar Template Pronto`**.

### Fluxo B — Customizar um template oficial já existente no seu Zabbix
1. Clique em **`Zabbix Dry-Run`** na barra superior.
2. Selecione o perfil do servidor Zabbix (ou informe a URL + API Token de sessão).
3. Na seção **"Puxar Template direto do Zabbix"**, busque o template (ex.: `Linux by Zabbix agent`), mantenha marcada a opção **Clonar com novo UUID e sufixo `(Custom)`** e clique em **`Puxar e Customizar`**.
4. Clique em **`Auditar`** para identificar triggers ruidosas (`last()` em métrica volátil, janelas curtas `< 15m`, falta de histerese ou limiares hardcoded) e use os botões de **Quick Fix** de 1 clique para corrigir automaticamente.
5. Ajuste janelas ou adicione receitas componíveis usando o botão **`+ Mesclar`** na barra esquerda (sem apagar o que já existe).

### Fluxo C — Monitorar um host fora do padrão (API, Nobreak/UPS, Sensor, Script)
1. No **Modo Bloco**, clique em **`+ API REST / Serviço Web`**, **`+ Equipamento SNMP / IoT`** ou **`+ Host Customizado / Script`**.
2. No próprio bloco de recurso (ou no Inspetor à direita), selecione as métricas compatíveis (ex.: *Endpoint HTTP JSON*, *Campo extraído via JSONPath*, *Temperatura via OID SNMP*, *External Check*).
3. Para adicionar descoberta automática (discos, partições, interfaces SNMP ou serviços Windows), clique em um dos **Presets LLD (1 clique)** na sidebar esquerda.
4. Sempre que tiver dúvida sobre um campo, clique no ícone **`?`** ao lado do rótulo (ou em **`Doc ?`** na topbar) para abrir a explicação prática com link direto para a documentação oficial da versão escolhida (`6.0`, `6.4` ou `7.0`).

### Fluxo D — Validar no Zabbix (Dry-Run) e Exportar Direto para o Servidor
1. Clique em **`Salvar`** para gravar no banco do TemplateCraftZ (cada salvamento gera uma revisão imutável consultável em **`Revisões`**, com rollback em 1 clique).
2. Opcionalmente, clique em **`Diff 6↔7`** para inspecionar as diferenças de exportação entre versões do Zabbix.
3. No menu **`Exportar ▾`**, você pode:
   - **`Exportar direto para o Zabbix…`**:
     1. Clique em **`1. Testar Conexão`** para validar o servidor e detectar a versão exata (`6.0`, `6.4` ou `7.0`).
     2. Clique em **`2. Validar Dry-Run (importcompare)`** — o próprio Zabbix valida 100% do YAML sem gravar nada e devolve o diff exato.
     3. Escolha o modo de exportação no servidor:
        - **Criar novo no Zabbix:** garante que não sobrescreve um template já existente (retorna alerta se o nome já existir).
        - **Sobrescrever existente:** reconcilia automaticamente os UUIDs remotos e atualiza o template no Zabbix.
        - **Versionar no Zabbix:** cria automaticamente uma nova cópia (`v2`, `v3` ou sufixo personalizado) com UUIDv4 novos sem tocar no template atual.
     4. Marque a caixa de confirmação e clique em **`3. Exportar direto para o Zabbix`**.
   - **`Baixar YAML`** / **`Baixar XML`**: download compatível com importação manual no Zabbix.
   - **`Salvar em gitops_templates/`**: grava o YAML determinístico na pasta local para pipelines GitOps.

### 3.7 Simulador Visual de Fadiga (Testar antes de publicar)
Antes mesmo de levar o template para o Zabbix, clique em **`Simular Fadiga`** na barra superior (ou no botão **`Simular`** dentro do Inspetor de qualquer trigger):
1. Escolha a trigger e um cenário de estresse (*Pico curto de 4 min*, *Sobrecarga sustentada*, *Oscilação / Flapping*, *Janela de backup 01:00–05:00*, *Reinicialização* ou *Personalizado*).
2. O gráfico SVG mostra a curva simulada, as linhas de **Disparo** e **Histerese**, as faixas de **Janela de Backup** e os períodos em **PROBLEM**.
3. O painel compara automaticamente **sua trigger vs. uma trigger ingênua `last()`**, mostrando o percentual de redução de ruído.
4. Você pode alterar temporariamente valores de macros `{$...}` dentro do modal para calibrar limiares/durações sem modificar o template antes de ter certeza.

### 3.8 Pacote Anti-Fadiga em 1 Clique (Templates importados / legados)
Ao puxar um template antigo do Zabbix ou importar um YAML/XML de terceiros, abra **`Auditar`** e clique em **`⚡ Aplicar Pacote Anti-Fadiga em Tudo`**: o TemplateCraftZ converte triggers instantâneas `last()` em janelas sustentadas, gera histerese de recuperação, extrai limiares para macros `{$...}` e adiciona `opdata` automaticamente.

### 3.9 Catálogo Compartilhado da Equipe
Clique em **`Catálogo`** na barra superior para buscar templates por nome, categoria (`Linux`, `Windows`, `Rede/SNMP`, `Web/API`, `Banco de Dados`), tags, favoritos (`★`) ou status (`Rascunho`, `Validado`, `Homologado`), e usar **`Clonar (1 clique)`** para começar a partir de um padrão homologado pelo time com novos UUIDs.

### 3.10 Promoção Segura (`Lab → Homologação → Produção`)
Clique em **`Promover`** na barra superior para passar pelo Quality Gate automático antes de publicar:
- **Lab:** exige `0` erros estruturais.
- **Homologação:** exige `0` erros + nota Anti-Fadiga `≥ 75` + Dry-Run `importcompare` aprovado.
- **Produção:** exige `0` erros + nota Anti-Fadiga `≥ 85` + Dry-Run `importcompare` + justificativa/ticket de mudança + papel `publisher`/`admin` (em modo `enforced`).

---

## 4. Atalhos e Recursos Úteis

- **Modo Bloco para templates grandes:** use o campo **`Buscar bloco no canvas…`** (`Enter` salta para o próximo), navegue clicando/arrastando o **Minimapa** no canto inferior direito, ou **solte um fio no vazio** para criar e conectar um bloco imediatamente no ponto do cursor.

- **Desfazer / Refazer:** `Ctrl+Z` / `Ctrl+Y` (ou `Ctrl+Shift+Z`) e botões `↶` / `↷` na topbar.
- **Duplicar bloco:** selecione qualquer Item, Trigger, Macro ou Regra LLD e clique em **`Duplicar`** no Inspetor.
- **Modo Escuro / Claro:** ícone **Lua / Sol** na barra superior (salvo automaticamente no navegador).
- **Verificação de amarração:** toda trigger exibe o badge **`🔗 <Nome da Métrica>`** quando está vinculada corretamente ou **`⚠ Sem métrica vinculada`** se apontar para uma chave inexistente. Renomear a chave (`key_`) de um item atualiza automaticamente todas as triggers amarradas a ele.
