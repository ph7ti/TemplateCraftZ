import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;

/// Resultado de uma chamada à API.
class ApiResult {
  const ApiResult({required this.ok, required this.body});

  final bool ok;
  final String body;
}

/// Cliente HTTP mínimo, sem estado e sem dependência de servidor local.
///
/// A URL base vem da definição de compilação `API_BASE_URL`; sem ela, a tela
/// inicial apenas informa que a configuração falta.
class ApiClient {
  ApiClient({required String baseUrl, http.Client? client})
      : _baseUrl = baseUrl.trim(),
        _client = client ?? http.Client();

  final String _baseUrl;
  final http.Client _client;

  Future<ApiResult> ping() async {
    if (_baseUrl.isEmpty) {
      return const ApiResult(
        ok: false,
        body: 'Defina API_BASE_URL com --dart-define para testar o backend.',
      );
    }

    try {
      final response = await _client
          .get(Uri.parse(_baseUrl))
          .timeout(const Duration(seconds: 10));
      return ApiResult(
        ok: response.statusCode >= 200 && response.statusCode < 300,
        body: 'HTTP ${response.statusCode}\n${_preview(response.body)}',
      );
    } on IOException catch (error) {
      return ApiResult(ok: false, body: 'Falha de rede: $error');
    } on Exception catch (error) {
      return ApiResult(ok: false, body: 'Erro: $error');
    }
  }

  String _preview(String body) {
    if (body.isEmpty) return '(resposta vazia)';
    try {
      final decoded = jsonDecode(body);
      const encoder = JsonEncoder.withIndent('  ');
      final pretty = encoder.convert(decoded);
      return pretty.length > 400 ? '${pretty.substring(0, 400)}…' : pretty;
    } on FormatException {
      return body.length > 400 ? '${body.substring(0, 400)}…' : body;
    }
  }
}
