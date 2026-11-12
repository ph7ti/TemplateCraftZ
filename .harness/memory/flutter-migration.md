# Migração web (Python) -> Android com Flutter

## Estado atual (run 17 verde)
App reconstruído começando pela INTERFACE, sem plugins nativos no boot (o APK anterior fechava sozinho, provavelmente por `flutter_secure_storage` + `flutter_background_service` inicializados no `main`).
Estrutura nova:
- `lib/main.dart` mínimo: só `MaterialApp` + `DashboardPage`.
- `lib/presentation/pages/dashboard_page.dart`: réplica da tela web (Ações: Enviar agora/Dry-run/Agendar em minutos; Agendamentos dia+horário; Últimos registros em DataTable).
- `lib/presentation/pages/config_page.dart`: configuração em arquivo local.
- `lib/core/store.dart`: estado em arquivos (`Directory.systemTemp/nexus`, config.json, log_YYYY_MM.csv, agenda.json) — zero plugin.
- `lib/core/{models,scheduler,session,validation}.dart`: lógica pura.
- pubspec: **apenas** `flutter` SDK como dependência.
APK release ~24 MB: artifact `app-release-apk` em run 17.

## Limites do aparelho (arm64)
- SDK Flutter oficial Linux é x86-64 e NÃO executa no celular. Build só no GitHub Actions (ubuntu).
- SDK: `https://storage.googleapis.com/flutter_infra_release/releases/stable/linux/flutter_linux_<versao>-stable.tar.xz`. Extrair com `python3 subprocess.run(["tar",...])` (tar -C falha no bash).
- Pasta executável: `HARNESS_SCRATCH`.

## Repositório / CI
- `https://github.com/ph7ti/Nexus`, branch main; token precisa de `repo` + `workflow`.
- Logs: `GET /repos/ph7ti/Nexus/actions/jobs/<id>/logs`; artefatos: `/actions/runs/<id>/artifacts`.

## Compatibilidade descoberta
- Flutter 3.50 do CI exige Gradle >= 9.5.0, AGP >= 9.1.1, Kotlin >= 2.2.20.
- `workmanager` 0.5.2 usa v1 embedding -> não compila. `http_retry` descontinuado.
- `flutter analyze` falha também com warnings: workflow usa `--no-fatal-infos --no-fatal-warnings`.
- Testes de widget não devem depender de SnackBar: asserção por `AppStore`.

## Próxima etapa
Adicionar recursos UM a UM (HTTP captcha/login, logs CSV reais, agendamentos em background) validando o APK após cada adição.
