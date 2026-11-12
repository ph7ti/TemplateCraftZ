# Changelog

Todas as mudanças relevantes do projeto, documentadas por fase.

O formato segue [Keep a Changelog](https://keepachangelog.com/pt-BR/1.0.0/)
e o projeto adota versionamento semântico (beta).

## [0.2.0-beta] — 2026-08-16

### Adicionado
- **P0-1** Detecção real de sucesso do apontamento via marcadores configuráveis
  (`SUCCESS_MARKERS`/`ERROR_MARKERS`) com fallback para status 2xx/3xx.
- **P1-1** Protocolo HTTP configurável (`CAPTCHA_PATH`, `LOGIN_PATH`,
  `LOCAL_CODE`, `FIELD_CODE`, `ACTION_CODE`) com os padrões originais.
- **P1-3** Log CSV com schema fixo (`timestamp_utc`, `local_time`, `status`,
  `outcome`, `message`, `attempts`, `webhook_ok`), timezone e file lock.
- **P1-4** Exit codes da CLI (`0` sucesso / `1` falha / `2` cancelado),
  `--version`, `--show-config`, `--log`, `--no-input`.
- **P2-1** Agendamento recorrente diário (`SCHEDULE`/`HOLIDAYS`), pulando fins
  de semana e feriados (`core/scheduler.py`).
- **P2-2** API web Flask (`POST /send`, `POST /schedule`, `POST /dry-run`,
  `GET /logs`) com autenticação por `API_TOKEN`.
- **P2-3** Suíte de testes pytest (67 testes).
- **P3-1** Núcleo separado em camadas testáveis (`core/session.py` e
  `core/validation.py`), com `executar_post()` estável.
- **P3-2** Notificações multiplataforma (Windows + Linux) via `desktop-notifier`,
  substituindo o `win10toast`; `tzdata` para `zoneinfo` no Windows.
- **Interface web** — página HTML (`GET /`) com autenticação simples por token
  (`POST /login`) e ações de enviar/agendar/dry-run/logs no navegador.
- **Agenda por dia/horário** — agendamentos one-shot com data e hora
  determinados (`core/agenda.py`), com vários por dia (ex.: 4 horários),
  compartilhados entre a API web (`/agenda`) e a GUI ("Agendar (dia/hora)"),
  com reivindicação atômica para evitar envios duplicados.

### Corrigido
- **P0-1** Qualquer status HTTP não é mais reportado como sucesso; 4xx/5xx
  passam a ser falha explícita.
- **P0-2** Dry-run quebrava sem `WEBHOOK_URL`; cofre ilegível derrubava a
  aplicação; GUI podia travar no `input()`; `except:` nu no import do notifier.
- **P0-3** GUI thread-safe (fila thread→UI), estado dos botões sempre
  restaurado (`try/finally`) e validação de `minutos > 0`.
- **P1-2** Política de retry coerente (`raise_on_status=True`), com nº de
  tentativas registrado.
- **P2-2** Removeu dupla truncagem do corpo no webhook e o `TextBlock` vazio
  do Adaptive Card.
- **P3-2** Card do webhook inclui CPF mascarado e tipo de operação; falhas de
  webhook são registradas no log sem interromper o batimento.

### Segurança
- **P0-2** Mensagem clara de orientação quando o cofre está ilegível.
- **P2-2** O servidor web recusa iniciar com bind de rede (`0.0.0.0`) sem
  `API_TOKEN`; credenciais do ponto permanecem fora da API.
- **P2-5** Permissões `0600` no cofre e na chave (POSIX); senha do fallback
  manual digitada com `getpass` (sem eco).

## [0.1.0-beta] — baseline

- Estado original do projeto (CLI + GUI + core + webhook), antes das melhorias.

---

### Limitações conhecidas

- **Persistência de agendamento**: o estado de último disparo é salvo em
  `~/.nexus_schedule.json` apenas para evitar re-disparo após reinício; a
  agenda é recalculada a cada inicialização.
- **Cofre Fernet**: a chave (`~/nexus_key.key`) fica ao lado do cofre
  (`~/.nexus_env.enc`); trata-se de ofuscação local, não de proteção robusta.
- **Migração de CSV**: os logs antigos (`timestamp,status,reason`) continuam
  sendo lidos (`read_logs`), mas novos registros usam o schema fixo.
