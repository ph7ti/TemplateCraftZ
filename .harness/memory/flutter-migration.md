# Migração web (Python) -> Android com Flutter

Decisão do usuário: usar Flutter, escolhido em vez de KMPM. Refatoração Python -> Dart será feita com ajuda de IA; o usuário não vê problema nisso.

## Limite descoberto no aparelho (arm64-v8a, API 36)
- SDK Flutter oficial para Linux é **x86-64**. Não executa no aparelho; `flutter --version` é impossível localmente.
- URL correta: `https://storage.googleapis.com/flutter_infra_release/releases/stable/linux/flutter_linux_<versao>-stable.tar.xz` (o caminho `flutter_installers/...` dá 404). Stable encontrada: 3.47.9 / Dart 3.13.7.
- Pasta executável: `HARNESS_SCRATCH`. `/tmp`, `/data/local/tmp` e a workspace são bloqueados ou sem bit de execução.
- `tar -C` com caminho literal falha no bash do harness; extrair via `python3 subprocess.run(["tar","-xf",src,"-C",dst])` funciona.
- Instalado via pkg_install: openjdk-21, d8.

## Valores do toolchain Flutter 3.47.9 (para android/ à mão)
- Gradle 9.3.1, AGP 9.1.0, Kotlin 2.4.0, Java 17.
- `settings.gradle.kts` lê `flutter.sdk` de `android/local.properties` (obrigatório).
- `.gitignore` ignora `android/local.properties`; o workflow do CI o gera a partir de `$FLUTTER_ROOT`.

## Estrutura criada (workspace)
- `app_android/`: lib/main.dart, lib/services/api_client.dart, android/ completo (gradle kts), test/, pubspec.yaml, README.md.
- `.github/workflows/flutter-build.yml`: pub get, analyze, test, build apk release, upload artifact (working-directory app_android).
- GitHub: nenhum token configurado (doctor) e nenhum remote; usuário quer CI no próprio GitHub.

## Análise completa do Nexus (Python) — 2026-11-10

Projeto mapeado: CLI, GUI (CustomTkinter), Core (config, logger, post_core, scheduler, agenda, validation, session), Web API (Flask), Webhook (Adaptive Card).
Documento gerado: `app_android/ANALISE_MIGRACAO.md` com mapeamento módulo-a-módulo, dependências, estrutura alvo, ordem de implementação e riscos.
Próximo: iniciar Fase 1 (core puro + testes) ou gerar pubspec.yaml completo.
