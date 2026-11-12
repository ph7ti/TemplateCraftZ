// lib/core/post_core.dart
// Fluxo HTTP principal: GET captcha -> POST login -> avaliação -> resultado.
// Port de core/post_core.py — sem cofre/token, usa ConfigData direto.

import 'dart:async';

import 'package:http/http.dart' as http;

import 'models.dart';
import 'session.dart';
import 'validation.dart';

/// Executa o fluxo completo de batimento de ponto.
///
/// [config] configuração (CPF, SENHA, TARGET_URL, markers, paths, codes).
/// [client] cliente HTTP já configurado (com retry, headers, cookie jar).
/// [onProgress] callback opcional para informar etapas (ex.: 'captcha', 'login', 'done').
Future<ApiResult> executarPost({
  required ConfigData config,
  required http.Client client,
  void Function(String stage)? onProgress,
}) async {
  // Validação básica
  if (!config.isValidForExecution) {
    return ApiResult.failure(
      body: 'Configuração incompleta: CPF, SENHA e TARGET_URL são obrigatórios.',
    );
  }

  final baseUrl = _normalizeBaseUrl(config.targetUrl);
  final captchaUrl = '$baseUrl${config.captchaPath}';
  final loginUrl = '$baseUrl${config.loginPath}';

  // 1. GET captcha (obtém cookie ASPCAPTCHA)
  onProgress?.call('captcha');
  http.Response captchaResp;
  try {
    captchaResp = await client.get(Uri.parse(captchaUrl)).timeout(const Duration(seconds: 15));
  } on TimeoutException {
    return ApiResult.failure(body: 'Timeout ao obter captcha ($captchaUrl)');
  } on http.ClientException catch (e) {
    return ApiResult.failure(body: 'Erro de rede no captcha: $e');
  }

  if (captchaResp.statusCode >= 400) {
    return ApiResult.failure(
      body: 'Falha no captcha: HTTP ${captchaResp.statusCode}',
      statusCode: captchaResp.statusCode,
    );
  }

  // 2. POST login com credenciais + cookie do captcha
  onProgress?.call('login');

  final bodyFields = {
    'cpf': config.cpf,
    'senha': config.senha,
    'acao': config.actionCode,
    'cboCampo': config.fieldCode,
    'cboLocal': config.localCode,
  };

  final postHeaders = buildPostHeaders(baseUrl: baseUrl, postUrl: loginUrl);

  http.Response loginResp;
  try {
    loginResp = await client
        .post(Uri.parse(loginUrl), headers: postHeaders, body: bodyFields)
        .timeout(const Duration(seconds: 20));
  } on TimeoutException {
    return ApiResult.failure(body: 'Timeout no login ($loginUrl)');
  } on http.ClientException catch (e) {
    return ApiResult.failure(body: 'Erro de rede no login: $e');
  }

  // 3. Avalia resultado
  onProgress?.call('eval');
  final validation = avaliarResposta(
    statusCode: loginResp.statusCode,
    body: loginResp.body,
    successMarkers: config.successMarkers,
    errorMarkers: config.errorMarkers,
  );

  // 4. Monta resultado final
  final attempts = 1; // http_retry não expõe contador; aproximação
  final maskedCpf = _maskCpf(config.cpf);

  if (validation.ok) {
    return ApiResult.success(
      body: _buildSuccessMessage(
        statusCode: loginResp.statusCode,
        message: validation.message,
        cpfMasked: maskedCpf,
        operation: config.actionCode,
      ),
      statusCode: loginResp.statusCode,
    );
  } else {
    return ApiResult.failure(
      body: _buildFailureMessage(
        statusCode: loginResp.statusCode,
        reason: loginResp.reason ?? '',
        body: loginResp.body,
        message: validation.message,
        cpfMasked: maskedCpf,
        operation: config.actionCode,
      ),
      statusCode: loginResp.statusCode,
    );
  }
}

/// Normaliza URL base (garante esquema e remove trailing slash).
String _normalizeBaseUrl(String url) {
  var u = url.trim();
  if (!u.startsWith('http://') && !u.startsWith('https://')) {
    u = 'https://$u';
  }
  return u.replaceAll(RegExp(r'/$'), '');
}

/// Máscara CPF: mantém 3 primeiros dígitos.
String _maskCpf(String cpf) {
  final digits = cpf.replaceAll(RegExp(r'\D'), '');
  if (digits.length <= 3) return '*' * digits.length;
  return '${digits.substring(0, 3)}${'*' * (digits.length - 3)}';
}

/// Mensagem de sucesso padronizada (compatível com log Python).
String _buildSuccessMessage({
  required int statusCode,
  required String message,
  required String cpfMasked,
  required String operation,
}) {
  return 'Status $statusCode, $message | CPF: $cpfMasked | Operação: $operation';
}

/// Mensagem de falha padronizada.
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
