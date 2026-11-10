# App Android em Flutter

Aplicação nativa Flutter que substitui a versão web feita em Python.
O código é escrito no celular e compilado no GitHub Actions (runner Ubuntu
x86-64), que publica o APK como artefato — o SDK oficial do Flutter para
Linux é x86-64 e não executa em aparelho arm64.

## Estrutura

```
app_android/
├── lib/
│   ├── main.dart                 # app, tema e tela inicial
│   └── services/api_client.dart  # cliente HTTP, URL base via --dart-define
├── android/                      # Gradle (Kotlin DSL), manifesto, MainActivity
├── test/widget_test.dart
└── pubspec.yaml

.github/workflows/flutter-build.yml   # pub get, analyze, test e build apk
```

## Rodar o build pelo GitHub

1. Crie um repositório vazio em github.com (sem README, sem .gitignore).
2. Configure o token em **Settings → GitHub** do AndroidHarness.
3. Faça o push da branch `main`.

O workflow roda `flutter pub get`, `flutter analyze`, `flutter test` e
`flutter build apk --release`. Baixe o APK em **Actions → Build APK →
artifacts → app-release-apk** e instale no celular.

O `android/local.properties` é ignorado pelo git e gerado no CI a partir de
`$FLUTTER_ROOT` e `$ANDROID_SDK_ROOT`.

## URL do backend

O app não embute servidor. A base da API é injetada em tempo de compilação:

```bash
flutter build apk --release --dart-define=API_BASE_URL=https://sua-api.exemplo.com
```

Sem esse parâmetro, a tela inicial apenas indica que a configuração falta.
Para definir isso no CI, adicione ao passo de build do workflow:

```yaml
run: flutter build apk --release --dart-define=API_BASE_URL=https://sua-api.exemplo.com
```

## Portando a aplicação Python

1. Mapeie cada rota/tela do backend (Flask, Django, FastAPI) para uma pasta
   em `app_android/lib/features/`.
2. Isole a lógica de domínio em `lib/core/` como Dart puro, sem widgets —
   facilita testes e reutilização.
3. Substitua templates Jinja/HTML por widgets Material 3.
4. Troque `requests` por `package:http` (já configurado em
   `lib/services/api_client.dart`).
5. Se parte do processamento for pesada, mantenha o backend Python expondo
   JSON e consuma via HTTP, em vez de reescrever tudo em Dart.

## Toolchain

Escrito contra o Flutter stable 3.47.9 (Dart 3.13.7): Gradle 9.3.1,
Android Gradle Plugin 9.1.0, Kotlin 2.4.0, Java 17. O workflow usa o canal
`stable`, então a versão exata muda com o tempo.
