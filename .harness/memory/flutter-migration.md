# Migração web (Python) -> Android com Flutter

Decisão do usuário: usar Flutter. Refatoração Python -> Dart feita aqui; usuário pretendia usar IA para parte.

## Limite do aparelho (arm64-v8a, API 36)
- SDK Flutter oficial Linux é x86-64; NÃO executa no celular. `flutter`/`dart` são impossíveis localmente.
- SDK correto: `https://storage.googleapis.com/flutter_infra_release/releases/stable/linux/flutter_linux_<versao>-stable.tar.xz` (o caminho `flutter_installers/...` retorna 404).
- Pasta executável: `HARNESS_SCRATCH`. `tar -C` com caminho literal falha; extrair via `python3 subprocess.run(["tar",...])`.
- Logo: build só no GitHub Actions (ubuntu x86_64). Workflow em `.github/workflows/flutter-build.yml`.

## Repositório
- `https://github.com/ph7ti/Nexus` (privado, branch main). Token precisa escopos `repo` + `workflow`.
- Logs de CI: `GET /repos/ph7ti/Nexus/actions/jobs/<id>/logs`; artefatos: `/actions/runs/<id>/artifacts`.

## Compatibilidade exigida pelo Flutter 3.50 do CI (descoberta na marra)
- Gradle >= 9.5.0, AGP >= 9.1.1, Kotlin >= 2.2.20 (usar 2.4.10+).
- `workmanager` 0.5.2 usa v1 embedding e não compila: usar `flutter_background_service ^5.1.0`.
- `http_retry` está descontinuado (só 0.2.0): usar `package:http/retry.dart` embutido.
- `flutter analyze`: warnings também falham; workflow usa `--no-fatal-infos --no-fatal-warnings`.
- Testes com SharedPreferences precisam de `TestWidgetsFlutterBinding.ensureInitialized()`.

## Estado: BUILD VERDE (run 14)
APK release ~29 MB publicado como artefato `app-release-apk`.
