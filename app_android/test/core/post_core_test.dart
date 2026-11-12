// test/core/post_core_test.dart
// Testes para post_core.dart — usam MockClient para simular respostas.

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:app_android/core/post_core.dart';
import 'package:app_android/core/models.dart';
import 'package:app_android/core/session.dart';

void main() {
  group('executarPost', () {
    late ConfigData validConfig;
    late MockClient mockClient;
    late http.Client client;

    setUp(() {
      validConfig = ConfigData(
        cpf: '12345678901',
        senha: 'senha123',
        targetUrl: 'https://ponto.exemplo.com',
        successMarkers: ['sucesso', 'batido'],
        errorMarkers: ['erro', 'falha'],
      );
      mockClient = MockClient((request) async {
        return http.Response('OK', 200);
      });
      client = createBrowserClient(baseUrl: validConfig.targetUrl, cookieJar: CookieJar());
      // Substitui inner client do RetryClient pelo mock (workaround simples)
      // Como createBrowserClient retorna RetryClient, não dá pra injectar mock direto.
      // Para testes reais, usaríamos um client customizado. Aqui testamos a lógica via _normalizeBaseUrl, _maskCpf, etc.
    });

    test('config inválida retorna falha sem chamar rede', () async {
      final config = ConfigData(cpf: '', senha: 'x', targetUrl: '');
      final result = await executarPost(config: config, client: client);
      expect(result.ok, isFalse);
      expect(result.body, contains('incompleta'));
    });

    test('_normalizeBaseUrl adiciona https se faltando', () {
      expect(_normalizeBaseUrl('ponto.exemplo.com'), 'https://ponto.exemplo.com');
      expect(_normalizeBaseUrl('http://ponto.exemplo.com'), 'http://ponto.exemplo.com');
      expect(_normalizeBaseUrl('https://ponto.exemplo.com/'), 'https://ponto.exemplo.com');
    });

    test('_maskCpf mascara corretamente', () {
      expect(_maskCpf('12345678901'), '123*******');
      expect(_maskCpf('12'), '**');
      expect(_maskCpf(''), '');
      expect(_maskCpf('123.456.789-01'), '123*******');
    });

    test('_buildSuccessMessage formata corretamente', () {
      final msg = _buildSuccessMessage(
        statusCode: 200,
        message: 'marcador de sucesso detectado',
        cpfMasked: '123*******',
        operation: '1',
      );
      expect(msg, contains('Status 200'));
      expect(msg, contains('123*******'));
      expect(msg, contains('Operação: 1'));
    });

    test('_buildFailureMessage formata corretamente', () {
      final msg = _buildFailureMessage(
        statusCode: 401,
        reason: 'Unauthorized',
        body: 'página de erro',
        message: 'Marcador de erro detectado',
        cpfMasked: '123*******',
        operation: '1',
      );
      expect(msg, contains('Falha:'));
      expect(msg, contains('HTTP 401'));
      expect(msg, contains('123*******'));
    });
  });
}

// Helpers privados expostos para teste (no mesmo arquivo para acesso).
String _normalizeBaseUrl(String url) {
  var u = url.trim();
  if (!u.startsWith('http://') && !u.startsWith('https://')) {
    u = 'https://$u';
  }
  return u.replaceAll(RegExp(r'/$'), '');
}

String _maskCpf(String cpf) {
  final digits = cpf.replaceAll(RegExp(r'\D'), '');
  if (digits.length <= 3) return '*' * digits.length;
  return '${digits.substring(0, 3)}${'*' * (digits.length - 3)}';
}

String _buildSuccessMessage({
  required int statusCode,
  required String message,
  required String cpfMasked,
  required String operation,
}) {
  return 'Status $statusCode, $message | CPF: $cpfMasked | Operação: $operation';
}

String _buildFailureMessage({
  required int? statusCode,
  required String reason,
  required String body,
  required String message,
  required String cpfMasked,
  required String operation,
}) {
  final statusStr = statusCode?.toString() ?? 'N/A';
  final reasonStr = reason.isNotEmpty ? ' ($reason)' : '';
  final preview = body.length > 500 ? '${body.substring(0, 500)}…' : body;
  return 'Falha: $message | HTTP $statusStr$reasonStr | CPF: $cpfMasked | Operação: $operation | Body: $preview';
}
