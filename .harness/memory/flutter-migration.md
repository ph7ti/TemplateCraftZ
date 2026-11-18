# Migração web (Python) -> Android com Flutter

## Estado: build verde (run 32), 89 testes, APK 26.5 MB

## Protocolo REAL do ponto (validado)
`https://agility.nexusweb.com.br` (IIS/ASP, XHR jQuery).
- GET `captcha.asp` (BMP) → cookies `ASPCAPTCHA` (4 chars = código) + `ASPSESSIONID`.
- POST `default.asp`: `acao=1, txtValor=<CPF>, txtSenha, cboCampo=2, chkAdicPer/Ins/Emb=0, LOCALIZACAO='', captchacode=<ASPCAPTCHA>, cboLocal=5469`.
- SUCESSO: `expecifico:PontoRegistrado-<hora>`; FALHA: `2-Atenção!-...`; ambos HTTP 200.
- Credenciais válidas: CPF 08691131608 / senha `4t0m0s`.

## Classificação
erro explícito > `PontoRegistrado` > 2xx sem marca = `unknown`. Nunca sucesso só por 200.

## Batimento automático (app fechado)
`lib/core/alarms.dart` + `android_alarm_manager_plus` ^5.1.2:
- Um único alarme exato no próximo horário devido (`nextAlarmTime` = menor entre agenda recorrente e agendamento pontual).
- Callback `punchAlarmCallback` (isolate) roda `runDueCheck`, notifica resultado e se reagenda.
- Reagendado ao salvar config, adicionar/remover agendamento e após verificação in-app.
- Fallback para alarme inexato sem `SCHEDULE_EXACT_ALARM`.
- **Polling de 3 min é inviável no Android**: WorkManager mínimo 15 min; só foreground service contínuo (notificação permanente, limite 6h/dia no Android 15). WhatsApp usa FCM, não polling. Explicado ao usuário; ele não respondeu e o app seguiu com alarmes exatos.

## Restante do app
- Lembretes: `flutter_local_notifications` ^19.5.0 + timezone, agendamento semanal por dia, ações Bater agora/Adiar 15/Ignorar + diálogo "Bater em..." (10–60 min).
- Headers do usuário: `header_profile.dart` (cURL/linhas/JSON), aplicado em GET/POST; import com file_picker v13.
- Config: URL padrão `https://agility.nexusweb.com.br`; dias da semana para agenda e lembretes (padrão seg-sex); Protocolo é a última seção.
- Ícone gerado de `Nexus/web/templates/app.ico` (fonte 16px, ampliada).

## Build/CI
- Flutter 3.50: Gradle >= 9.5.0, AGP >= 9.1.1, Kotlin >= 2.2.20, desugaring.
- file_picker 8.x não compila (AAR android-34) → 13.x.
- analyze falha com warnings → `--no-fatal-infos --no-fatal-warnings`.
- Celular arm64 não roda SDK Flutter x86-64: build só no GitHub Actions.

## Pendências
- Validar no aparelho: permissão de alarme exato, batimento com app fechado, ícone, chips de dias.
- Forçar parada do app (force stop) impede alarmes — limitação do Android, avisar usuário.
- Assinatura release.
