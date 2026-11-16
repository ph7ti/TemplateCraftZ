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

const _configSemMarcadores = ConfigData(
  cpf: '12345678901',
  senha: 'segredo',
  targetUrl: 'https://ponto.exemplo.com',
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

  group('excerptBody', () {
    test('achata espaços e trunca', () {
      expect(excerptBody('a\n\n  b   c'), 'a b c');
      expect(excerptBody('x' * 300).endsWith('…'), isTrue);
      expect(excerptBody(''), '');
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

    test('sucesso envia cookie e campos do formulário', () async {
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
      expect(outcome.confirmed, isTrue);
      expect(outcome.status, '200');
      expect(outcome.captchaCookie, 'XYZ987');

      expect(captured.method, 'POST');
      expect(captured.bodyFields['captchacode'], 'XYZ987');
      expect(captured.bodyFields['txtValor'], '12345678901');
      expect(captured.bodyFields['txtSenha'], 'segredo');
      expect(captured.bodyFields['cboLocal'], '5469');
      expect(captured.headers['Origin'], 'https://ponto.exemplo.com');
      // O servidor espera o cookie do captcha junto do formulário.
      expect(captured.headers['Cookie'], contains('ASPCAPTCHA=XYZ987'));
    });

    test('cookie é preservado quando o captcha redireciona', () async {
      late http.Request captured;

      final client = MockClient((request) async {
        if (request.url.path == '/captcha.asp') {
          return http.Response('', 302, headers: {
            'location': '/captcha2.asp',
            'set-cookie': 'ASPCAPTCHA=REDIR1; path=/',
          });
        }
        if (request.url.path == '/captcha2.asp') {
          return http.Response('', 200);
        }
        captured = request;
        return http.Response('sucesso', 200);
      });

      final outcome = await executarPost(config: _config, client: client);

      expect(outcome.captchaCookie, 'REDIR1');
      expect(captured.headers['Cookie'], contains('ASPCAPTCHA=REDIR1'));
      expect(captured.bodyFields['captchacode'], 'REDIR1');
    });

    test('marcador de erro na resposta vira falha', () async {
      final client = MockClient((request) async {
        if (request.method == 'GET') return http.Response('', 200);
        return http.Response('erro ao registrar', 200);
      });

      final outcome = await executarPost(config: _config, client: client);

      expect(outcome.result.ok, isFalse);
      expect(outcome.message, contains('erro'));
      expect(outcome.confirmed, isFalse);
    });

    test('2xx sem marca de registro fica não confirmado', () async {
      final client = MockClient((request) async {
        if (request.method == 'GET') return http.Response('', 200);
        return http.Response('qualquer coisa', 200);
      });

      final outcome =
          await executarPost(config: _configSemMarcadores, client: client);

      expect(outcome.result.ok, isTrue);
      expect(outcome.confirmed, isFalse);
      expect(outcome.message, contains('não confirmado'));
    });

    test('PontoRegistrado confirma mesmo sem marcadores configurados', () async {
      final client = MockClient((request) async {
        if (request.method == 'GET') return http.Response('', 200);
        return http.Response('expecifico:PontoRegistrado-08:45', 200);
      });

      final outcome =
          await executarPost(config: _configSemMarcadores, client: client);

      expect(outcome.result.ok, isTrue);
      expect(outcome.confirmed, isTrue);
      expect(outcome.message, contains('08:45'));
    });

    test('mensagem de credencial inválida é falha sem marcadores', () async {
      final client = MockClient((request) async {
        if (request.method == 'GET') return http.Response('', 200);
        return http.Response('2-Atenção!-CPF ou senha inválida.', 200);
      });

      final outcome =
          await executarPost(config: _configSemMarcadores, client: client);

      expect(outcome.result.ok, isFalse);
      expect(outcome.confirmed, isFalse);
      expect(outcome.message, contains('CPF ou senha'));
    });

    test('envia cabeçalho de AJAX no POST', () async {
      late http.Request captured;
      final client = MockClient((request) async {
        if (request.method == 'GET') return http.Response('', 200);
        captured = request;
        return http.Response('PontoRegistrado-08:45', 200);
      });

      await executarPost(config: _config, client: client);

      expect(captured.headers['X-Requested-With'], 'XMLHttpRequest');
    });

    test('2xx com marcador configurado é confirmado', () async {
      final client = MockClient((request) async {
        if (request.method == 'GET') return http.Response('', 200);
        return http.Response('registro efetuado com sucesso', 200);
      });

      final outcome = await executarPost(config: _config, client: client);

      expect(outcome.result.ok, isTrue);
      expect(outcome.confirmed, isTrue);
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
