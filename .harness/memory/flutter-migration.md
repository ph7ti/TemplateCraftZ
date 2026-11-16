# Migração web (Python) -> Android com Flutter

## Estado: build verde (run 22), APK 24.7 MB, 53 testes
App reconstruído pela interface; somente Dart puro (`http`).

## Lição central: "sucesso" do app não é registro no backend
O sistema de ponto responde 200 mesmo sem registrar. Duas correções aplicadas:
1. `package:http` NÃO guarda cookies como `requests.Session`; o POST precisa enviar `Cookie: ASPCAPTCHA=...` explicitamente (feito em `post_core.dart`).
2. GET do captcha segue redirecionamentos manualmente (`followRedirects` desligado, até 5 hops) para não perder `Set-Cookie` de respostas 3xx.
3. Resultado só é `confirmed` quando um marcador de sucesso casa com o corpo. Sem marcadores: `outcome = unknown`, UI diz "não confirmado" (chip âmbar "incerto").
4. Log guarda trecho do corpo da resposta (180 chars) para calibrar marcadores.

## Arquivos-chave
- `lib/main.dart`: só MaterialApp + DashboardPage.
- `lib/presentation/pages/dashboard_page.dart`: réplica da tela web + ticker 30s (`enableTicker`).
- `lib/presentation/pages/config_page.dart`: credenciais, protocolo, marcadores de sucesso/erro, agenda.
- `lib/core/post_core.dart`: captcha -> login -> avaliação; `PostOutcome{confirmed, finalUrl, captchaCookie}`; `cookiesFrom`, `excerptBody`.
- `lib/core/store.dart`: config.json, log CSV com aspas, agenda.json, last_run.json em `Directory.systemTemp/nexus`; `clientFactory` injetável.
- `lib/core/{models,scheduler,session,validation}.dart`: puro.

## Testes
- `testWidgets` usa relógio falso: I/O real não completa. Fluxos de arquivo/rede só em testes puros.
- `flutter analyze` falha com warnings: workflow usa `--no-fatal-infos --no-fatal-warnings`.

## Ambiente / CI
- Celular é arm64: SDK Flutter x86-64 não roda aqui. Build só no GitHub Actions.
- Flutter 3.50 exige Gradle >= 9.5.0, AGP >= 9.1.1, Kotlin >= 2.2.20.
- Repo `ph7ti/Nexus`; artefato `app-release-apk`.

## Próximos
1. Usuário calibrar marcadores olhando o trecho de resposta no log.
2. Webhook Adaptive Card após o envio.
3. Foreground service para agendar com app fechado (introduzir isolado).
4. Assinatura release + ícone definitivo.
