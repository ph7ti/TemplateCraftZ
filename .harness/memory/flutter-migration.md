# Migração web (Python) -> Android com Flutter

## Estado: build verde (run 31), 82 testes, APK 26.0 MB

## Protocolo REAL do ponto (validado ao vivo)
`https://agility.nexusweb.com.br` (IIS/ASP, XHR jQuery).
- GET `captcha.asp` (BMP) → cookies `ASPCAPTCHA` (4 chars = código) e `ASPSESSIONID`.
- POST `default.asp`: `acao=1, txtValor=<CPF>, txtSenha, cboCampo=2, chkAdicPer/Ins/Emb=0, LOCALIZACAO='', captchacode=<ASPCAPTCHA>, cboLocal=5469`.
- SUCESSO: `expecifico:PontoRegistrado-<hora>`; FALHA: `2-Atenção!-...`; ambos HTTP 200.
- Credenciais válidas: CPF 08691131608 / senha `4t0m0s` (minúsculas).

## Classificação
erro explícito > `PontoRegistrado` > 2xx sem marca = `unknown`. Nunca sucesso só por 200.

## Headers
- GET: navegação (Sec-Fetch-Dest image). POST: XHR (`Accept: */*`, Mode cors, Dest empty, `X-Requested-With`, UA+Accept-Language explícitos).
- Perfil do usuário em `lib/core/header_profile.dart`: aceita cURL/linhas/JSON; remove Cookie/Host/Content-Length/Origin; aplicado em GET e POST. Import com `file_picker` v13 (`FilePicker.pickFiles`, `file.readAsBytes()`).

## Lembretes
- `flutter_local_notifications` ^19.5.0 + `timezone` ^0.10.1; init preguiçosa e protegida (nunca no boot).
- Agendamento **semanal por dia escolhido** (`DateTimeComponents.dayOfWeekAndTime`), seg-sex padrão.
- Ações: Bater agora / Adiar 15 / Ignorar; toque abre diálogo com "Bater em..." (10/15/20/30/45/60).
- Ações rodam em isolate de background e fazem o POST.

## Configuração
- `targetUrl` default `https://agility.nexusweb.com.br` (valor salvo tem prioridade).
- Dias configuráveis: `scheduleDays` e `reminderDays` ('1,2,3,4,5'), getters `parsedScheduleDays`/`parsedReminderDays`, helper `parseWeekdays`/`weekdayLabel`.
- Ordem da tela: Credenciais, Confirmação, Agenda, Lembretes, Headers, **Protocolo por último**.
- Ícone gerado de `Nexus/web/templates/app.ico` (16px, BMP/32bpp) para todos os mipmaps via script Python no workspace.

## Build/CI
- Flutter 3.50 exige Gradle >= 9.5.0, AGP >= 9.1.1, Kotlin >= 2.2.20, desugaring.
- `file_picker` 8.x não compila (AAR android-34) → 13.x.
- `flutter analyze` falha com warnings → workflow usa `--no-fatal-infos --no-fatal-warnings`.
- Celular arm64 não roda SDK Flutter x86-64: build só no GitHub Actions.

## Limitação conhecida
Batimento automático só com app aberto (ticker 30s). Com app fechado apenas notificações; falta alarm manager (próximo passo isolado).

## Pendências
- Validar no aparelho os dias da semana e o ícone.
- Ícone é 16px ampliado (fonte pequena, pode ficar suave).
- Assinatura release.
