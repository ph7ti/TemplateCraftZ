# Nexus | Ponto Digital

Sistema automatizado para **batimento de ponto digital**, com execução imediata,
agendamento (one-shot e diário recorrente), interface gráfica, API web local e
integração com webhooks (Microsoft Teams / Power Automate).

> Use apenas em ambientes autorizados e em conformidade com as políticas da
> empresa responsável pelo sistema de ponto eletrônico.

---

## Estrutura do projeto

```text
Nexus/
├── cli/
│   └── cli.py              → CLI (envio, agendamento, dry-run, schedule, logs)
├── ui/
│   └── gui.py              → Interface gráfica (CustomTkinter)
├── core/
│   ├── config.py           → credenciais (env → cofre Fernet) + configurações
│   ├── logger.py           → log CSV mensal (schema fixo, file lock)
│   ├── post_core.py        → fluxo HTTP principal (captcha → login)
│   └── scheduler.py        → agenda diária recorrente (dias úteis)
├── web/
│   └── app.py              → API web Flask (token + subprocesso do CLI)
├── scripts/                → gerenciamento do serviço web (bash + Python)
│   ├── setup_web.sh        → instalação/configuração (bind, porta, token)
│   ├── start_web.sh        → inicialização
│   ├── stop_web.sh         → interrupção
│   ├── status_web.sh       → verificação de status
│   └── generate_token.py   → geração de token
├── send_webhook.py         → notificação opcional (Adaptive Card)
├── tests/                  → suíte pytest
├── logs/                   → CSVs mensais (gerados em execução)
├── requirements.txt        → dependências de runtime
├── requirements-dev.txt    → dependências de desenvolvimento (pytest)
├── pyproject.toml          → metadados do projeto
└── CHANGELOG.md
```

---

## Instalação

```bash
python -m venv .venv
source .venv/bin/activate        # Linux/macOS
# .venv\Scripts\activate         # Windows

pip install -r requirements.txt
```

Para desenvolvimento/testes:

```bash
pip install -r requirements-dev.txt
pytest
```

---

## Linha de comando (CLI)

Todos os comandos usam o caminho `cli/cli.py`:

```bash
python cli/cli.py                 # envio imediato
python cli/cli.py --delay 10      # agenda o envio em 10 minutos (one-shot)
python cli/cli.py --dry-run       # simula sem enviar requisições
python cli/cli.py --schedule      # agenda diária recorrente (SCHEDULE)
python cli/cli.py --show-config   # exibe a configuração (valores mascarados)
python cli/cli.py --log 20        # exibe os últimos 20 registros de log
python cli/cli.py --version       # exibe a versão
python cli/cli.py --no-input ...  # não pede credenciais interativamente
```

**Exit codes** (interpretados pela API web):

| Código | Significado |
|---|---|
| `0` | Sucesso |
| `1` | Falha |
| `2` | Agendamento cancelado |

Na primeira execução sem credenciais configuradas, o CLI pede os dados
interativamente e os salva no cofre criptografado.

---

## Interface gráfica

```bash
python ui/gui.py
```

Funcionalidades: envio imediato, agendamento (minutos), **agendamento por dia e
horário** (botão "Agendar (dia/hora)" — permite criar vários por dia, ex.: 4
horários), cancelamento, configuração das variáveis e ajuda integrada.

---

## API web (Flask)

Servidor REST leve que executa o CLI como subprocesso (usando `sys.executable`).

```bash
python web/app.py
```

### Autenticação

`API_TOKEN` é obrigatório. Envie o header:

```http
Authorization: Bearer <API_TOKEN>
```

O servidor **recusa iniciar** com bind de rede (`API_BIND=0.0.0.0`) sem
`API_TOKEN`. Para uso local, o padrão é `127.0.0.1`.

### Endpoints

| Método | Rota | Descrição |
|---|---|---|
| `GET` | `/` | Interface web (página HTML com login e ações) |
| `POST` | `/login` | Valida o token do formulário da interface (`{"token": ...}`) |
| `POST` | `/send` | Envia imediatamente |
| `POST` | `/schedule` | Agenda one-shot (`{"delay": <minutos>}`) |
| `POST` | `/dry-run` | Simula sem enviar |
| `GET` | `/logs?limit=N` | Últimos N registros de log |
| `GET` | `/agenda` | Lista agendamentos pendentes (dia/horário) |
| `POST` | `/agenda` | Cria agendamento (`{"date": "YYYY-MM-DD", "time": "HH:MM"}`) |
| `DELETE` | `/agenda/<id>` | Remove um agendamento |

### Interface web

Abra no navegador:

```text
http://127.0.0.1:5000/        (local)
http://192.168.0.116:5000/    (LAN, se configurado com bind 0.0.0.0)
```

A página exibe um formulário de **autenticação simples**: informe o token
(mesmo `API_TOKEN`). Ele é validado em `/login`, mantido apenas na sessão da
aba (`sessionStorage`) e enviado no header `Authorization: Bearer` a cada ação.
A interface oferece **Enviar agora**, **Dry-run**, **Agendar (minutos)**,
**Agendamentos (dia e horário)** — com a possibilidade de criar vários
agendamentos por dia — e a tabela de **últimos registros** (`/logs`).

### Agendamento por dia e horário

Além do `--delay` (minutos), há uma **agenda de apontamentos** para dia e
horário determinados, compartilhada entre a API web e a GUI. Os agendamentos
ficam em `~/.nexus_agenda.json` e são disparados automaticamente quando o
horário chega (um worker dentro da API web e outro na GUI, com reivindicação
atômica para evitar envio duplicado).

```bash
# criar (pode criar vários por dia — ex.: 4 horários)
curl -X POST http://127.0.0.1:5000/agenda \
  -H "Authorization: Bearer $API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"date": "2026-08-18", "time": "08:45"}'

# listar pendentes
curl -H "Authorization: Bearer $API_TOKEN" http://127.0.0.1:5000/agenda

# remover
curl -X DELETE -H "Authorization: Bearer $API_TOKEN" http://127.0.0.1:5000/agenda/<id>
```

### Exemplos com `curl`

```bash
curl -X POST http://127.0.0.1:5000/send \
  -H "Authorization: Bearer $API_TOKEN"

curl -X POST http://127.0.0.1:5000/schedule \
  -H "Authorization: Bearer $API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"delay": 5}'

curl -X POST http://127.0.0.1:5000/dry-run \
  -H "Authorization: Bearer $API_TOKEN"

curl http://127.0.0.1:5000/logs?limit=10 \
  -H "Authorization: Bearer $API_TOKEN"
```

> As credenciais do ponto **não** são gerenciadas pela API (permanecem no
> CLI/GUI). A API apenas dispara o CLI, que resolve as credenciais localmente.

---

## Gerenciamento do serviço web (scripts)

Os scripts em `scripts/` gerenciam o ciclo de vida do serviço web
(configurar, iniciar, parar, gerar token e verificar status). São **bash
(POSIX/Linux)** e usam o Python do projeto (`.venv/bin/python`, com fallback
para `python3`). A configuração fica em `~/.nexus_web.env` (permissão `0600`),
separada do cofre de credenciais do ponto, e é injetada no serviço como
variáveis de ambiente — o mesmo mecanismo que `web/app.py` já lê via
`load_api_config()`.

| Operação | Comando |
|---|---|
| Instalar/configurar | `scripts/setup_web.sh` |
| Iniciar | `scripts/start_web.sh` |
| Parar | `scripts/stop_web.sh` |
| Gerar token | `python scripts/generate_token.py` |
| Verificar status | `scripts/status_web.sh` |

### Configurar (`setup_web.sh`)

```bash
# interativo (pergunta bind, porta e token)
scripts/setup_web.sh

# não-interativo — apenas localhost
scripts/setup_web.sh --bind 127.0.0.1 --port 5000 --non-interactive

# não-interativo — acessível pela LAN (token obrigatório)
scripts/setup_web.sh --bind 0.0.0.0 --port 5000 --non-interactive

# define um token específico ou força a geração de um novo
scripts/setup_web.sh --token "<meu-token>" --non-interactive
scripts/setup_web.sh --generate-token --non-interactive
```

Valida `bind` (loopback ou IP/host), porta (1–65535) e token (não vazio, sem
espaços). Bind de rede (`0.0.0.0`/IP não-loopback) exige token. A gravação é
atômica e com `chmod 600`.

### Iniciar (`start_web.sh`)

```bash
scripts/start_web.sh
```

Inicia `web/app.py` em segundo plano com as configurações salvas, grava o PID
em `~/.nexus_web.pid` e o log em `~/.nexus_web.log`. Evita segunda instância
(por PID e por porta) e aguarda a aplicação responder antes de concluir.

### Parar (`stop_web.sh`)

```bash
scripts/stop_web.sh
```

Interrompe a instância (SIGTERM, com SIGKILL de segurança) e remove o PID.
É seguro repetir: sem serviço em execução, apenas informa e limpa PIDs obsoletos.

### Gerar token (`generate_token.py`)

```bash
python scripts/generate_token.py            # 256 bits de entropia
python scripts/generate_token.py --length 64
python scripts/generate_token.py --prefix "nexus_"
```

Usa `secrets.token_urlsafe` (entropia do sistema; mínimo 16 bytes). O token é
usado em `Authorization: Bearer <token>`.

### Verificar status (`status_web.sh`)

```bash
scripts/status_web.sh
```

Informa se o serviço está configurado, o `bind`/`porta`/`token` (mascarado),
se há processo em execução e se está respondendo (HTTP). Exit codes: `0`
executando e respondendo; `1` parado (ou estado parcial); `2` não configurado.

---

## Variáveis de configuração

| Variável | Obrigatória | Descrição |
|---|---|---|
| `CPF` | ✅ | Usuário/login |
| `SENHA` | ✅ | Senha de autenticação |
| `TARGET_URL` | ✅ | URL do sistema de ponto |
| `WEBHOOK_URL` | ❌ | Endpoint de webhook/notificação |
| `SUCCESS_MARKERS` | ❌ | Substrings (separadas por `,`) que indicam sucesso no HTML |
| `ERROR_MARKERS` | ❌ | Substrings que indicam erro no HTML |
| `CAPTCHA_PATH` | ❌ | Caminho do captcha (padrão `/captcha.asp`) |
| `LOGIN_PATH` | ❌ | Caminho do login (padrão `/default.asp`) |
| `LOCAL_CODE` | ❌ | Valor de `cboLocal` (padrão `5469`) |
| `FIELD_CODE` | ❌ | Valor de `cboCampo` (padrão `2`) |
| `ACTION_CODE` | ❌ | Valor de `acao` (padrão `1`) |
| `SCHEDULE` | ❌ | Horários da agenda diária (ex.: `08:45,13:00,14:20,18:00`) |
| `HOLIDAYS` | ❌ | Feriados em `YYYY-MM-DD` (ex.: `2026-01-01,2026-12-25`) |
| `API_TOKEN` | ❌ | Token de autenticação da API web |
| `API_BIND` | ❌ | Bind da API (padrão `127.0.0.1`) |
| `API_PORT` | ❌ | Porta da API (padrão `5000`) |

As variáveis são resolvidas nesta ordem: **variáveis de ambiente** → **cofre
criptografado** (`~/.nexus_env.enc` + `~/nexus_key.key`) → **entrada manual**.

---

## Protocolo de batimento

1. `GET {TARGET_URL}{CAPTCHA_PATH}` → obtém o cookie `ASPCAPTCHA`.
2. `POST {TARGET_URL}{LOGIN_PATH}` com `CPF`, `SENHA`, o cookie do captcha e os
   campos fixos (`acao`, `cboCampo`, `cboLocal`), simulando um navegador Chrome.
3. A resposta é avaliada:
   - status `4xx/5xx` → **falha**;
   - se `SUCCESS_MARKERS` estiver configurado, o HTML deve conter ao menos um
     marcador de sucesso (e nenhum de `ERROR_MARKERS`);
   - sem marcadores configurados, vale o status `2xx/3xx`.

> Para calibrar os marcadores, use `--dry-run` (mostra a configuração) e
> homologação contra o sistema real.

---

## Segurança

- Credenciais armazenadas com Fernet, mas a **chave fica ao lado do cofre**
  (no `~/`). Trata-se de ofuscação local, não de proteção robusta contra
  acesso local.
- A API web exige `API_TOKEN` e recusa bind de rede sem ele.

---

## Testes

```bash
pytest
```

A suíte cobre configuração, núcleo (`post_core`), logger, webhook, scheduler,
CLI e API web (com `requests` mockado e diretórios temporários).
