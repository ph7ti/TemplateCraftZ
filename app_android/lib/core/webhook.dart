// lib/core/webhook.dart
// Envio de Adaptive Card (Teams / Power Automate), portado de send_webhook.py.
// Usa apenas package:http — nenhum plugin de plataforma.

import 'dart:convert';

import 'package:http/http.dart' as http;

/// Resultado do envio do webhook.
class WebhookResult {
  const WebhookResult({required this.ok, required this.statusCode, this.error});

  final bool ok;
  final int? statusCode;
  final String? error;
}

/// Dados exibidos no card.
class WebhookPayload {
  const WebhookPayload({
    required this.status,
    required this.reason,
    required this.outcome,
    required this.message,
    this.body = '',
    this.cpfMasked,
    this.operation,
    this.time,
  });

  final String status;
  final String reason;
  final String outcome;
  final String message;
  final String body;
  final String? cpfMasked;
  final String? operation;
  final DateTime? time;
}

/// Monta o Adaptive Card 1.5 (mesma estrutura do projeto Python).
Map<String, dynamic> buildAdaptiveCard(WebhookPayload payload) {
  final when = payload.time ?? DateTime.now();
  final timeStr = '${_two(when.day)}/${_two(when.month)}/${when.year} '
      '${_two(when.hour)}:${_two(when.minute)}:${_two(when.second)}';

  final facts = <Map<String, String>>[
    {'title': 'Time', 'value': timeStr},
    {'title': 'Status', 'value': payload.status},
    {'title': 'Outcome', 'value': payload.outcome},
    {'title': 'Reason', 'value': payload.reason.isEmpty ? '-' : payload.reason},
  ];
  if (payload.cpfMasked != null && payload.cpfMasked!.isNotEmpty) {
    facts.add({'title': 'CPF', 'value': payload.cpfMasked!});
  }
  if (payload.operation != null && payload.operation!.isNotEmpty) {
    facts.add({'title': 'Operação', 'value': payload.operation!});
  }

  final cardBody = <Map<String, dynamic>>[
    {
      'type': 'TextBlock',
      'text': 'Resultado do POST',
      'weight': 'Bolder',
      'size': 'Medium',
      'wrap': true,
    },
    {
      'type': 'Container',
      'style': 'emphasis',
      'bleed': true,
      'items': [
        {'type': 'FactSet', 'facts': facts},
      ],
    },
    {'type': 'TextBlock', 'text': payload.message, 'wrap': true},
    {
      'type': 'TextBlock',
      'text': payload.body.isEmpty ? '-' : payload.body,
      'wrap': true,
    },
  ];

  return {
    r'$schema': 'http://adaptivecards.io/schemas/adaptive-card.json',
    'type': 'AdaptiveCard',
    'version': '1.5',
    'body': cardBody,
  };
}

/// Envelope esperado pelo Power Automate / Teams.
Map<String, dynamic> buildEnvelope(Map<String, dynamic> card) {
  return {
    'attachments': [
      {
        'contentType': 'application/vnd.microsoft.card.adaptive',
        'contentUrl': null,
        'content': card,
      },
    ],
  };
}

/// Envia o card ao endpoint, sem repetir em caso de falha.
Future<WebhookResult> sendWebhook({
  required String url,
  required WebhookPayload payload,
  http.Client? client,
  Duration timeout = const Duration(seconds: 30),
}) async {
  final ownClient = client == null;
  final httpClient = client ?? http.Client();

  try {
    final body = jsonEncode(buildEnvelope(buildAdaptiveCard(payload)));
    final response = await httpClient
        .post(
          Uri.parse(url),
          headers: const {'Content-Type': 'application/json; charset=utf-8'},
          body: body,
        )
        .timeout(timeout);

    final ok = response.statusCode >= 200 && response.statusCode < 300;
    return WebhookResult(
      ok: ok,
      statusCode: response.statusCode,
      error: ok ? null : _short(response.body),
    );
  } catch (error) {
    return WebhookResult(ok: false, statusCode: null, error: '$error');
  } finally {
    if (ownClient) httpClient.close();
  }
}

String _two(int value) => value.toString().padLeft(2, '0');

String _short(String value) {
  final flat = value.replaceAll(RegExp(r'\s+'), ' ').trim();
  return flat.length > 160 ? '${flat.substring(0, 160)}…' : flat;
}
