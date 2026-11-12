# Análise do Projeto Nexus (Python) → Plano de Migração Flutter/Dart

## Visão Geral

O **Nexus** é um sistema de automação de batimento de ponto digital com:
- **CLI** (`cli/cli.py`): execução imediata, agendada, dry-run, logs
- **GUI** (`ui/gui.py`): CustomTkinter, notificações desktop, agendamentos
- **Core** (`core/`): configuração criptografada, logger CSV, fluxo HTTP, scheduler
- **Web API** (`web/app.py`): Flask + subprocesso CLI, token auth, agenda one-shot
- **Webhook** (`send_webhook.py`): Adaptive Card 1.5 para Teams/Power Automate

---

## Módulos Core (Lógica de Negócio → `lib/core/`)

| Arquivo Python | Responsabilidade | Alvo Flutter (`lib/core/`) |
|---|---|---|
| `config.py` | Cofre Fernet (`~/.nexus_env.enc` + `~/nexus_key.key`), fallback env→manual | `config.dart` — `FlutterSecureStorage` + `shared_preferences` |
| `logger.py` | CSV mensal `logs/log_YYYY_MM.csv` com lock (fcntl/threading) | `logger.dart` — `path_provider` + arquivo local, sem lock (single-process) |
| `post_core.py` | Fluxo HTTP: GET captcha → POST login → avaliação markers | `post_core.dart` — `http` + `http_retry` + headers Chrome |
| `scheduler.py` | Agenda recorrente diária (dias úteis + feriados), estado JSON | `scheduler.dart` — mesmo algoritmo, persistência `shared_preferences` |
| `agenda.py` | Agendamentos one-shot (dia+hora), arquivo JSON + lock | `agenda.dart` — `shared_preferences` ou `sqflite` |
| `validation.py` | `parse_markers`, `avaliar_resposta` (regras D1) | `validation.dart` — funções puras, 1:1 |
| `session.py` | `requests.Session` com UA Chrome, retry, Sec-Fetch headers | `session.dart` — `http.Client` customizado com `RetryPolicy` |

---

## Camada de Apresentação

| Componente Python | Flutter Equivalente |
|---|---|
| `cli/cli.py` (argparse) | **Não porta** — CLI não existe no Flutter; substituído por botões na UI |
| `ui/gui.py` (CustomTkinter) | `lib/presentation/` — Material 3, `Provider`/`Riverpod` para estado |
| `web/app.py` (Flask) | **Não porta** — API web local não faz sentido no app nativo; endpoints viram métodos diretos |
| `scripts/*.sh` | **Não porta** — gestão de serviço systemd/launchd irrelevante no Android |

---

## Dependências Python → Pacotes Flutter (pubspec.yaml)

| Python | Flutter (pub.dev) | Notas |
|---|---|---|
| `requests` + `urllib3` | `http` + `http_retry` | |
| `cryptography` (Fernet) | `encrypt` + `pointycastle` | Fernet = AES-128-CBC + HMAC-SHA256 |
| `customtkinter` | **Material 3 nativo** | Sem dependência extra |
| `flask` | **Removido** | API web vira chamadas diretas |
| `desktop-notifier` | `flutter_local_notifications` | |
| `tzdata` | `timezone` / `intl` | ZoneInfo → `TZDateTime` |
| `fcntl` (lock) | **Não necessário** | App Flutter é single-process |
| `subprocess` (CLI) | **Removido** | Lógica roda in-process |
| `pytest` | `flutter_test` + `mocktail` | |

---

## Estrutura de Diretórios Proposta (`app_android/`)

```
app_android/
├── lib/
│   ├── main.dart                    # App, tema, rota inicial
│   ├── core/
│   │   ├── config.dart              # SecureStorage + prefs
│   │   ├── logger.dart              # CSV local (path_provider)
│   │   ├── post_core.dart           # Fluxo HTTP principal
│   │   ├── scheduler.dart           # Recorrente diária
│   │   ├── agenda.dart              # One-shot dia/hora
│   │   ├── validation.dart          # Markers + avaliar_resposta
│   │   ├── session.dart             # HttpClient com retry + headers
│   │   └── models.dart              # ApiResult, Schedule, LogEntry
│   ├── presentation/
│   │   ├── home_page.dart           # Tela principal (substitui GUI)
│   │   ├── config_page.dart         # Configurar variáveis
│   │   ├── schedule_page.dart       # Agendar (minutos)
│   │   ├── agenda_page.dart         # Agenda dia/hora (lista + add/remove)
│   │   ├── logs_page.dart           # Visualizar CSV
│   │   └── widgets/                 # Componentes reutilizáveis
│   └── services/
│       ├── api_client.dart          # Já existe (HTTP genérico)
│       ├── webhook_service.dart     # send_webhook → Adaptive Card
│       └── notification_service.dart# flutter_local_notifications
├── android/                         # Já configurado
├── test/
│   ├── core/                        # Unit tests (validation, scheduler, etc.)
│   └── widget_test.dart             # Já existe
├── pubspec.yaml
└── analysis_options.yaml
```

---

## Mapeamento de Fluxos Críticos

### 1. Batimento de Ponto (POST)
```
Python: executar_post() → GET captcha → POST login → avaliar_resposta → log_event → send_webhook
Dart:   PostCore.execute() → http.get(captcha) → http.post(login) → Validation.avaliar() → Logger.log() → WebhookService.send()
```

### 2. Configuração (Cofre)
```
Python: env vars → Fernet(~/.nexus_env.enc) → fallback input()
Dart:   Platform.environment → FlutterSecureStorage → fallback ConfigPage (UI)
```

### 3. Agendamentos
- **Recorrente diária** (`scheduler.py`): `next_run()` → `run_worker()` → dispara `executar_post`
- **One-shot** (`agenda.py`): JSON `~/.nexus_agenda.json` + `claim_due()` → `fire_callback`

Em Flutter: **um único `SchedulerService`** que roda em `Timer.periodic` (foreground service se necessário) e verifica ambos os tipos.

### 4. Logs
- Python: CSV mensal com lock → `read_logs(limit)`
- Dart: mesmo schema CSV, sem lock, lido via `File.readAsLines()` + `CsvToListConverter`

### 5. Webhook (Teams/Power Automate)
- Python: `send_webhook()` monta Adaptive Card 1.5 + retry
- Dart: mesma estrutura JSON, `http.post` com `jsonEncode`, `WebhookService.send()`

---

## Ordem de Implementação Sugerida

| Fase | Entregável | Arquivos Principais |
|---|---|---|
| **1. Core puro (sem UI)** | Testes unitários passando | `validation.dart`, `scheduler.dart`, `session.dart`, `models.dart` |
| **2. Config + Logger** | Persistência segura + CSV | `config.dart` (FlutterSecureStorage), `logger.dart` |
| **3. PostCore + Webhook** | Fluxo HTTP completo | `post_core.dart`, `webhook_service.dart` |
| **4. Agenda unificada** | Recorrente + one-shot | `agenda.dart`, `scheduler.dart` → `SchedulerService` |
| **5. UI (Material 3)** | Telas equivalentes à GUI | `home_page.dart`, `config_page.dart`, `schedule_page.dart`, `agenda_page.dart`, `logs_page.dart` |
| **6. Notificações + Foreground** | Notificações locais + worker em bg | `notification_service.dart`, `android/...` (WorkManager/Service) |
| **7. Build & CI** | APK assinado no GitHub Actions | Já configurado (`.github/workflows/flutter-build.yml`) |

---

## Pontos de Atenção (Riscos)

1. **Foreground Service no Android** — agendamentos recorrentes/one-shot precisam rodar com app em background. Use `flutter_background_service` ou `workmanager` + `AndroidForegroundService`.
2. **FlutterSecureStorage** — no Android usa `Keystore`; a chave não fica "ao lado do cofre" como no Python (melhoria real de segurança).
3. **CSV logs** — `path_provider` dá diretório `getApplicationDocumentsDirectory()`; não usa pasta do projeto.
4. **Timezone** — `tzdata` → `timezone` package + `TZDateTime` (inicializar com `initializeTimeZones()`).
5. **Fernet migration** — se já houver cofre Python, escreva utilitário de migração única (ler chave, descriptar, gravar no SecureStorage). Não tente portar Fernet byte-a-byte; use `encrypt` package que já implementa Fernet.
6. **Headers Chrome** — replicar exatamente `SEC_FETCH_HEADERS` + `User-Agent` no `session.dart` para manter compatibilidade com o servidor de ponto.

---

## Próximos Passos Imediatos

1. **Criar `lib/core/models.dart`** — `ApiResult`, `Schedule`, `LogEntry`, `ConfigData`.
2. **Portar `validation.py` → `validation.dart`** — funções puras, cobertas por testes.
3. **Portar `scheduler.py` → `scheduler.dart`** — algoritmo idêntico, testes de `next_run`.
4. **Implementar `session.dart`** — `HttpClient` com retry, headers, cookie jar manual (captcha cookie).
5. **Configurar `pubspec.yaml`** com todas as dependências listadas acima.

Quer que eu comece pela **Fase 1** (core puro + testes) ou prefere que eu gere primeiro o `pubspec.yaml` completo com as versões travadas?
