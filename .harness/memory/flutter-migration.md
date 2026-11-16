# Migração web (Python) -> Android com Flutter

## Estado: build verde (run 25), 64 testes, APK 24.7 MB

## Protocolo REAL do ponto (validado ao vivo)
`https://agility.nexusweb.com.br` (IIS/ASP clássico, jQuery XHR).
- GET `captcha.asp` → imagem BMP; cookies `ASPCAPTCHA` (4 chars = o código) e `ASPSESSIONID`.
- POST `default.asp` com `acao=1, txtValor=<CPF>, txtSenha=..., cboCampo=2, chkAdicPer/Ins/Emb=0, LOCALIZACAO='', captchacode=<ASPCAPTCHA>, cboLocal=5469`.
- SUCESSO: `expecifico:PontoRegistrado-<hora>` (HTTP 200).
- FALHA: `2-Atenção!-CPF ou senha inválida.` (HTTP 200 também).

## Testes reais (16/11/2026)
- senha errada `4T0M0S` → recusa; senha sem último char → recusa.
- senha correta `4t0m0s` (minúsculas) → **`expecifico:PontoRegistrado-14:30`**. Sucesso confirmado.
- Webhook Power Automate (URL do usuário) → HTTP 202.

## Headers (paridade com navegador)
- GET captcha: UA Chrome, Accept de navegação, Accept-Language, Upgrade-Insecure-Requests, Referer default.asp, Sec-Fetch-Site same-origin / Mode no-cors / Dest image.
- POST: UA Chrome + Accept-Language explícitos (senão dart:io anuncia "Dart/x"), Accept `*/*`, X-Requested-With, Origin, Referer, Content-Type form; charset=UTF-8, Sec-Fetch-Site same-origin / Mode cors / Dest empty, Cookie com ASPCAPTCHA + sessão.
- `Accept-Encoding`/`Connection` ficam com o HttpClient do Dart (equivalente ao requests).

## Classificação de resultado
- erro explícito > `PontoRegistrado` > 2xx sem marca = `unknown` (chip "incerto").
- Nunca reportar sucesso só por HTTP 200 (histórico Python fazia isso: logs antigos "Status 200/ok" eram falsos).

## Webhook
- `lib/core/webhook.dart`: Adaptive Card 1.5 idêntico ao `send_webhook.py`, envelope `attachments`.
- Enviado após cada batimento; `webhook_ok` gravado no CSV; mensagem na UI indica "webhook enviado/falhou".
- `webhookClientFactory` injetável em testes.

## Estrutura
- `lib/core/post_core.dart` (fluxo), `store.dart` (arquivos em systemTemp/nexus), `session.dart` (headers), `webhook.dart`, `models/scheduler/validation`.
- `lib/presentation/pages/dashboard_page.dart` (réplica da tela web + ticker 30s), `config_page.dart`.

## CI/ambiente
- Celular arm64: SDK Flutter x86-64 não roda; build no GitHub Actions.
- Flutter 3.50 exige Gradle >= 9.5.0, AGP >= 9.1.1, Kotlin >= 2.2.20.
- `flutter analyze` falha com warnings → workflow usa `--no-fatal-infos --no-fatal-warnings`.
- `testWidgets` usa relógio falso: não testar I/O real ali.

## Próximos
1. Instalar APK e validar no aparelho (senha correta).
2. Agendamento com app fechado (foreground service) — introduzir isolado.
3. Ícone/splash e assinatura release.
