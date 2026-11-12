// test/core/post_core_test.dart
// Testes para post_core.dart — caminho de validação e fluxo HTTP com mock.

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'package:app_android/core/post_core.dart';
import 'package:app_android/core/models.dart';
import 'package:app_android/core/session.dart';

void main() {
  final validConfig = ConfigData(
    cpf: '12345678901',
    senha: 'senha123',
    targetUrl: 'https://ponto.exemplo.com',
    successMarkers: const ['sucesso'],
    errorMarkers: const ['erro'],
  );

  test('config inválida retorna falha sem chamar rede', () async {
    final client = MockClient((request) async => http.Response('OK', 200));
    final result = await executarPost(
      config: const ConfigData(cpf: '', senha: 'x', targetUrl: ''),
      client: client,
    );
    expect(result.ok, isFalse);
    expect(result.body, contains('incompleta'));
  });

  test('captcha com erro HTTP retorna falha', () async {
    final client = MockClient((request) async => http.Response('erro', 500));
    final result = await executarPost(config: validConfig, client: client);
    expect(result.ok, isFalse);
    expect(result.body, contains('captcha'));
    expect(result.statusCode, 500);
  });

  test('login com marcador de sucesso retorna sucesso', () async {
    final client = MockClient((request) async {
      if (request.method == 'GET') {
        return http.Response('captcha', 200);
      }
      return http.Response('operacao com sucesso', 200);
    });

    final result = await executarPost(config: validConfig, client: client);
    expect(result.ok, isTrue);
    expect(result.statusCode, 200);
    expect(result.body, contains('123*******'));
  });

  test('login sem marcador de sucesso retorna falha', () async {
    final client = MockClient((request) async {
      if (request.method == 'GET') {
        return http.Response('captcha', 200);
      }
      return http.Response('nada relevante', 200);
    });

    final result = await executarPost(config: validConfig, client: client);
    expect(result.ok, isFalse);
  });

  test('fluxo reporta etapas via onProgress', () async {
    final stages = <String>[];
    final client = MockClient((request) async {
      if (request.method == 'GET') return http.Response('captcha', 200);
      return http.Response('sucesso', 200);
    });

    await executarPost(
      config: validConfig,
      client: client,
      onProgress: stages.add,
    );

    expect(stages, containsAllInOrder(['captcha', 'login', 'eval']));
  });

  test('CookieJar compartilha cookies entre captcha e login', () {
    final jar = CookieJar();
    final uri = Uri.parse('https://ponto.exemplo.com');
    jar.addFromHeaders(uri, ['ASPCAPTCHA=abc123; Path=/']);
    expect(jar.cookiesFor(uri).length, 1);
  });
}
