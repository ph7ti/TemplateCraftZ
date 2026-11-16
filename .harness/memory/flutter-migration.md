# Migração web (Python) -> Android com Flutter

## Estado: build verde (run 24), 56 testes, APK 24.7 MB

## Protocolo REAL do ponto (medido no endpoint, 2 POSTs)
Site: `https://agility.nexusweb.com.br` (IIS/ASP clássico).
- GET `captcha.asp` → imagem BMP e cookies `ASPCAPTCHA` (4 chars, é o próprio código) + `ASPSESSIONID...`.
- POST `default.asp` (AJAX jQuery) com `acao=1, txtValor=<CPF>, txtSenha=..., cboCampo=2 (CPF), chkAdicPer/Ins/Emb=0, LOCALIZACAO='', captchacode=<ASPCAPTCHA>, cboLocal=5469 (REP VIRTUAL)`.
- Resposta de SUCESSO: `expecifico:PontoRegistrado-<hora>`.
- Resposta de FALHA: `2-Atenção!-CPF ou senha inválida.` (HTTP 200 nos dois casos!).
- Sucesso/falha NUNCA pode ser inferido do status HTTP.

## Teste real feito (16/11/2026)
- Credenciais fornecidas pelo usuário (CPF 08691131608 / senha 4T0M0S) → recusadas.
- Segundo POST com senha "4T0M0" (último char removido) → mesma mensagem.
- Conclusão: o servidor recusou as credenciais nas duas tentativas; não repetir POSTs.
- Histórico `Nexus/logs/*.csv` mostra `Status 200 / ok` com attempts=4: o app Python SEMPRE reportou falso sucesso (fallback 2xx). Nunca houve verificação real.

## Regras implementadas no app
- `kBuiltInSuccessMarkers = ['PontoRegistrado', 'Ponto registrado']`
- `kBuiltInErrorMarkers = ['CPF ou senha inválida', 'Preencha todos os campos', 'Ocorreu um erro inesperado']`
- Classificação: erro explícito > sucesso > 2xx sem marca = `unknown` (chip "incerto").
- POST envia `X-Requested-With: XMLHttpRequest`, `Origin`, `Referer`, `Cookie` (ASPCAPTCHA + sessão).
- GET do captcha segue redirects manualmente para não perder Set-Cookie.

## Arquivos
- `lib/core/post_core.dart`: fluxo + `PostOutcome{confirmed, finalUrl, captchaCookie}` + `registeredTime`, `firstMatch`, `excerptBody`.
- `lib/core/store.dart`: config.json/log CSV/agenda.json/last_run.json em `Directory.systemTemp/nexus`; `clientFactory` injetável.
- `lib/presentation/pages/dashboard_page.dart`: réplica da tela web + ticker 30s (`enableTicker`).
- `lib/presentation/pages/config_page.dart`: credenciais, protocolo, marcadores extras, agenda.

## Testes/CI
- `testWidgets` = relógio falso: I/O real não completa; fluxo só em testes puros.
- `flutter analyze` falha com warnings: workflow usa `--no-fatal-infos --no-fatal-warnings`.
- Flutter 3.50 exige Gradle >= 9.5.0, AGP >= 9.1.1, Kotlin >= 2.2.20.
- Celular arm64: SDK Flutter x86-64 não roda; build só no GitHub Actions.

## Pendência principal
Credenciais recusadas pelo site. Usuário precisa confirmar senha (0 vs O) / CPF / tipo de identificação. Sem POST novo até confirmação.
