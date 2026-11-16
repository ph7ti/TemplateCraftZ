// test/core/webhook_test.dart
// Adaptive Card e envio do webhook.

import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'package:app_android/core/webhook.dart';

const _payload = WebhookPayload(
  status: '200',
  reason: 'OK',
  outcome: 'success',
  message: 'Ponto registrado às 14:30',
  body: 'expecifico:PontoRegistrado-14:30',
  cpfMasked: '086*******',
  operation: '1',
);

void main() {
  test('card tem a estrutura do projeto Python', () {
    final card = buildAdaptiveCard(_payload);

    expect(card['type'], 'AdaptiveCard');
    expect(card['version'], '1.5');
    final body = card['body'] as List<dynamic>;
    expect((body.first as Map)['text'], 'Resultado do POST');

    final container = body[1] as Map<String, dynamic>;
    final factSet = (container['items'] as List).first as Map<String, dynamic>;
    final facts = (factSet['facts'] as List).cast<Map<String, String>>();
    final titles = facts.map((f) => f['title']).toList();

    expect(titles, containsAll(['Time', 'Status', 'Outcome', 'Reason', 'CPF', 'Operação']));
    expect(facts.firstWhere((f) => f['title'] == 'Status')['value'], '200');
  });

  test('envelope embrulha o card como anexo', () {
    final envelope = buildEnvelope(buildAdaptiveCard(_payload));
    final attachments = envelope['attachments'] as List;
    expect(attachments.length, 1);
    expect(
      (attachments.first as Map)['contentType'],
      'application/vnd.microsoft.card.adaptive',
    );
  });

  test('envia JSON com content-type correto', () async {
    late http.Request captured;
    final client = MockClient((request) async {
      captured = request;
      return http.Response('', 202);
    });

    final result = await sendWebhook(
      url: 'https://example.com/flow',
      payload: _payload,
      client: client,
    );

    expect(result.ok, isTrue);
    expect(result.statusCode, 202);
    expect(captured.method, 'POST');
    expect(captured.headers['Content-Type'], contains('application/json'));
    final decoded = jsonDecode(captured.body) as Map<String, dynamic>;
    expect(decoded['attachments'], isA<List>());
  });

  test('status fora de 2xx vira falha', () async {
    final client = MockClient((request) async => http.Response('erro', 500));

    final result = await sendWebhook(
      url: 'https://example.com/flow',
      payload: _payload,
      client: client,
    );

    expect(result.ok, isFalse);
    expect(result.statusCode, 500);
    expect(result.error, contains('erro'));
  });

  test('exceção de rede vira falha tratada', () async {
    final client = MockClient((request) async {
      throw http.ClientException('sem rede');
    });

    final result = await sendWebhook(
      url: 'https://example.com/flow',
      payload: _payload,
      client: client,
    );

    expect(result.ok, isFalse);
    expect(result.error, contains('sem rede'));
  });
}
