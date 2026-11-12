// test/core/post_core_test.dart
// Fluxo captcha -> login, com HTTP simulado.

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'package:app_android/core/models.dart';
import 'package:app_android/core/post_core.dart';

const _config = ConfigData(
  cpf: '12345678901',
  senha: 'segredo',
  targetUrl: 'https://ponto.exemplo.com',
  successMarkers: ['sucesso'],
  errorMarkers: ['erro'],
);

void main() {
  group('normalizeBaseUrl', () {
    test('adiciona esquema quando ausente', () {
      expect(normalizeBaseUrl('ponto.exemplo.com'), 'https://ponto.exemplo.com');
    });

    test('preserva http e remove barras finais', () {
      expect(normalizeBaseUrl('http://a.com///'), 'http://a.com');
    });
  });

  group('extractCookie', () {
    test('lê o valor do cookie pedido', () {
      final response = http.Response('', 200, headers: {
        'set-cookie': 'ASPCAPTCHA=ABC123; path=/; HttpOnly',
      });
      expect(extractCookie(response, 'ASPCAPTCHA'), 'ABC123');
    });

    test('retorna null quando o cookie não existe', () {
      final response = http.Response('', 200, headers: {
        'set-cookie': 'outro=1; path=/',
      });
      expect(extractCookie(response, 'ASPCAPTCHA'), isNull);
    });
  });

  group('executarPost', () {
    test('configuração incompleta não faz requisição', () async {
      var called = false;
      final client = MockClient((request) async {
        called = true;
        return http.Response('', 200);
      });

      final outcome = await executarPost(
        config: const ConfigData(),
        client: client,
      );

      expect(called, isFalse);
      expect(outcome.result.ok, isFalse);
      expect(outcome.message, contains('incompleta'));
    });

    test('captcha com erro HTTP encerra o fluxo', () async {
      final client = MockClient((request) async => http.Response('erro', 500));

      final outcome = await executarPost(config: _config, client: client);

      expect(outcome.result.ok, isFalse);
      expect(outcome.status, '500');
      expect(outcome.message, contains('captcha'));
    });

    test('sucesso envia cookie do captcha e campos do formulário', () async {
      late http.Request captured;

      final client = MockClient((request) async {
        if (request.method == 'GET') {
          return http.Response('', 200, headers: {
            'set-cookie': 'ASPCAPTCHA=XYZ987; path=/',
          });
        }
        captured = request;
        return http.Response('operacao com sucesso', 200);
      });

      final outcome = await executarPost(config: _config, client: client);

      expect(outcome.result.ok, isTrue);
      expect(outcome.status, '200');
      expect(captured.method, 'POST');
      expect(captured.bodyFields['captchacode'], 'XYZ987');
      expect(captured.bodyFields['txtValor'], '12345678901');
      expect(captured.bodyFields['txtSenha'], 'segredo');
      expect(captured.bodyFields['cboLocal'], '5469');
      expect(captured.headers['Origin'], 'https://ponto.exemplo.com');
    });

    test('marcador de erro na resposta vira falha', () async {
      final client = MockClient((request) async {
        if (request.method == 'GET') return http.Response('', 200);
        return http.Response('erro ao registrar', 200);
      });

      final outcome = await executarPost(config: _config, client: client);

      expect(outcome.result.ok, isFalse);
      expect(outcome.message, contains('erro'));
    });

    test('sem marcador de sucesso configurado aceita 2xx', () async {
      final client = MockClient((request) async {
        if (request.method == 'GET') return http.Response('', 200);
        return http.Response('qualquer coisa', 200);
      });

      final outcome = await executarPost(
        config: const ConfigData(
          cpf: '1',
          senha: '2',
          targetUrl: 'https://a.com',
        ),
        client: client,
      );

      expect(outcome.result.ok, isTrue);
    });

    test('erro de login 401 é falha', () async {
      final client = MockClient((request) async {
        if (request.method == 'GET') return http.Response('', 200);
        return http.Response('nao autorizado', 401);
      });

      final outcome = await executarPost(config: _config, client: client);

      expect(outcome.result.ok, isFalse);
      expect(outcome.status, '401');
    });

    test('informa as etapas na ordem', () async {
      final stages = <String>[];
      final client = MockClient((request) async {
        if (request.method == 'GET') return http.Response('', 200);
        return http.Response('sucesso', 200);
      });

      await executarPost(config: _config, client: client, onStage: stages.add);

      expect(stages, equals(['captcha', 'login', 'avaliacao']));
    });

    test('falha de rede no captcha é tratada', () async {
      final client = MockClient((request) async {
        throw http.ClientException('sem rede');
      });

      final outcome = await executarPost(config: _config, client: client);

      expect(outcome.result.ok, isFalse);
      expect(outcome.message, contains('sem rede'));
    });
  });
}
