# Migração web (Python) -> Android com Flutter

## Estado: build verde (run 30), 77 testes, APK 26.0 MB

## Protocolo REAL do ponto (validado)
`https://agility.nexusweb.com.br` (IIS/ASP, jQuery XHR).
- GET `captcha.asp` → BMP; cookies `ASPCAPTCHA` (4 chars = código) e `ASPSESSIONID`.
- POST `default.asp`: `acao=1, txtValor=<CPF>, txtSenha, cboCampo=2, chkAdicPer/Ins/Emb=0, LOCALIZACAO='', captchacode=<ASPCAPTCHA>, cboLocal=5469`.
- SUCESSO: `expecifico:PontoRegistrado-<hora>`; FALHA: `2-Atenção!-...`; ambos HTTP 200.
- Credenciais válidas do usuário: CPF 08691131608 / senha `4t0m0s` (minúsculas!). Confirmado `PontoRegistrado-14:30`.

## Classificação
- erro explícito > `PontoRegistrado` > 2xx sem marca = `unknown` (chip "incerto").
- Nunca reportar sucesso só por HTTP 200.

## Headers
- GET: navegação com Sec-Fetch-Dest image; POST: XHR (Accept */*, Mode cors, Dest empty, X-Requested-With, UA+Accept-Language explícitos).
- **Perfil do usuário** (`lib/core/header_profile.dart`): aceita cURL, linhas ou JSON; remove Cookie/Host/Content-Length/Origin; aplicado em GET e POST. Import por arquivo via `file_picker` v13 (`FilePicker.pickFiles`, `file.readAsBytes()`, sem `withData`/`bytes`).

## Lembretes (`lib/core/reminders.dart`)
- `flutter_local_notifications` ^19.5.0, `timezone` ^0.10.1. Inicialização preguiçosa e protegida (nunca no boot).
- Diário por horário (`zonedSchedule`, exactAllowWhileIdle com fallback inexato), ações Bater agora / Adiar 15 / Ignorar, toque abre diálogo com "Bater em..." (10/15/20/30/45/60).
- Ações rodam em isolate de background (`notificationTapBackground`), fazem o POST e mostram notificação de resultado.
- Android: permissões POST_NOTIFICATIONS, RECEIVE_BOOT_COMPLETED, SCHEDULE/USE_EXACT_ALARM + receivers do plugin no manifesto.
- Limitação atual: batimento automático só roda com o app aberto (ticker 30s); com app fechado apenas as notificações disparam.

## Build/CI
- Flutter 3.50 exige Gradle >= 9.5.0, AGP >= 9.1.1, Kotlin >= 2.2.20, desugaring.
- `file_picker` 8.x não compila (AAR em android-34 exige compileSdk 36) → usar 13.x.
- `flutter analyze` falha com warnings → `--no-fatal-infos --no-fatal-warnings`.
- Celular arm64 não roda o SDK Flutter (x86-64): build só no GitHub Actions.

## Próximos
1. Validar no aparelho: permissão de notificação, alarme exato, diálogo e ações.
2. Batimento automático com app fechado (alarm manager) — próximo passo isolado.
3. Ícone/splash e assinatura release.
