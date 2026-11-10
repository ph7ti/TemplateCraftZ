# App Android — migração da web (Python) para Flutter

Aplicação nativa Flutter que substitui a versão web feita em Python.
Este diretório **não roda `flutter` no celular**: o SDK oficial de Linux é
x86-64 e o aparelho é arm64-v8a. O código é escrito aqui e compilado no
GitHub Actions (runner Ubuntu x86-64), que publica o APK como artefato.

## Estrutura

```
app_android/
├── lib/
│   ├── main.dart                 # app, tema e tela inicial
│   └── services/api_client.dart  # cliente HTTP, URL base via --dart-define
├── android/app/src/main/         # manifesto e MainActivity
├── pubspec.yaml
└── analysis_options.yaml
```

## Build no celular

```bash
git add .
git commit -m "app flutter inicial"
git push origin main
```

O workflow `.github/workflows/flutter-build.yml` roda `pub get`, `analyze`,
`test` e `build apk --release`. Baixe o APK em **Actions → Build APK →
artifacts → app-release-apk**.

## URL do backend

O app não embute servidor. A base da API é injetada em tempo de compilação:

```bash
flutter build apk --release --dart-define=API_BASE_URL=https://sua-api.exemplo.com
```

Sem esse parâmetro, a tela inicial apenas mostra a mensagem indicando que a
configuração falta.

## Portando a aplicação Python

1. Mapeie cada rota/tela do backend Python (Flask, Django, FastAPI) para uma
   pasta em `lib/features/`.
2. Isole a lógica de domínio em `lib/core/` como Dart puro, sem widgets —
   isso facilita testes e a futura reutilização.
3. Substitua templates Jinja/HTML por widgets Material 3.
4. Troque `requests` por `package:http` (já configurado em `api_client.dart`).
5. Se parte do processamento for pesada, mantenha o backend Python expondo
   JSON e consuma via HTTP, em vez de reescrever tudo em Dart.
