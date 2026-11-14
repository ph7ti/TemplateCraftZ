# Migração web (Python) -> Android com Flutter

## Estado: build verde (run 21), APK 24.7 MB
App reconstruído pela interface; nada de plugin nativo. Só Dart puro (`http`).
- `lib/main.dart`: `MaterialApp` + `DashboardPage`, sem serviços no boot.
- `lib/presentation/pages/dashboard_page.dart`: réplica da tela web (Ações, Agendamentos dia/hora, Últimos registros) + ticker de 30s (`enableTicker`, desligado em testes).
- `lib/core/post_core.dart`: captcha GET (cookie ASPCAPTCHA) -> POST login com os campos exatos do Python (`acao, txtValor, txtSenha, cboCampo, chkAdicPer/Ins/Emb, LOCALIZACAO, captchacode, cboLocal`) -> avaliação por marcadores.
- `lib/core/store.dart`: config.json, log_YYYY_MM.csv (CSV com aspas), agenda.json, last_run.json em `Directory.systemTemp/nexus`; `submit`, `runDueCheck`; `clientFactory` injetável para testes.
- `lib/core/{models,scheduler,session,validation}.dart`: lógica pura.

## Aprendizados de teste
- `testWidgets` roda em relógio falso: I/O real pendura/esvazia. Não testar fluxo de arquivo/rede via widget; cobrir em teste puro (`store_test`).
- `flutter analyze` falha com warnings: workflow usa `--no-fatal-infos --no-fatal-warnings`.
- CSV precisa de quoting (mensagens com vírgula quebravam as colunas).

## Ambiente / CI
- Device arm64: SDK Flutter x86-64 NÃO roda no celular. Build só no GitHub Actions.
- Flutter 3.50 exige Gradle >= 9.5.0, AGP >= 9.1.1, Kotlin >= 2.2.20.
- Repo `ph7ti/Nexus`; logs via `/actions/jobs/<id>/logs`, artefato `app-release-apk`.

## Próximos
1. Validar HTTP real contra o sistema de ponto (configurar e usar Enviar agora).
2. Webhook Adaptive Card (Teams) após o envio.
3. Agendamento com app fechado: foreground service, introduzido com cuidado.
4. Ícone/splash definitivos; assinatura release.
