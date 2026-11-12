// lib/core/post_core.dart
// Fluxo HTTP principal, portado de core/post_core.py:
//   GET captcha (cookie ASPCAPTCHA) -> POST login -> avaliação dos marcadores.
// Só usa dart:io/package:http — nenhum plugin de plataforma.

import 'dart:async';

import 'package:http/http.dart' as http;

import 'models.dart';
import 'session.dart';
import 'validation.dart';

/// Resultado detalhado de uma execução.
class PostOutcome {
  const PostOutcome({
    required this.result,
    required this.status,
    required this.reason,
    required this.message,
    required this.attempts,
    required this.responseBody,
  });

  final ApiResult result;
  final String status;
  final String reason;
  final String message;
  final int attempts;
  final String responseBody;
}

/// Executa o batimento completo.
///
/// [onStage] recebe 'captcha', 'login' e 'avaliacao' conforme o progresso.
Future<PostOutcome> executarPost({
  required ConfigData config,
  required http.Client client,
  void Function(String stage)? onStage,
}) async {
  if (!config.isValidForExecution) {
    return PostOutcome(
      result: ApiResult.failure(
        body: 'Configuração incompleta: CPF, SENHA e URL são obrigatórios.',
      ),
      status: '',
      reason: '',
      message: 'Configuração incompleta: CPF, SENHA e URL são obrigatórios.',
      attempts: 0,
      responseBody: '',
    );
  }

  final base = normalizeBaseUrl(config.targetUrl);
  final captchaUrl = joinPath(base, config.captchaPath);
  final loginUrl = joinPath(base, config.loginPath);

  // ---------------- 1. GET captcha ----------------
  onStage?.call('captcha');

  http.Response captchaResponse;
  try {
    captchaResponse = await client
        .get(
          Uri.parse(captchaUrl),
          headers: {
            'Referer': base.endsWith('/') ? base : '$base/',
            ...kSecFetchHeaders,
          },
        )
        .timeout(const Duration(seconds: 15));
  } on TimeoutException {
    return _failure(
      message: 'Erro captcha: tempo esgotado (${config.captchaPath})',
    );
  } on http.ClientException catch (error) {
    return _failure(message: 'Erro captcha: ${error.message}');
  } catch (error) {
    return _failure(message: 'Erro captcha: $error');
  }

  if (captchaResponse.statusCode >= 400) {
    return _failure(
      message: 'Erro captcha: ${captchaResponse.statusCode}',
      status: '${captchaResponse.statusCode}',
      reason: captchaResponse.reasonPhrase ?? '',
    );
  }

  final captchaCookie = extractCookie(captchaResponse, 'ASPCAPTCHA') ?? '';

  // ---------------- 2. POST login ----------------
  onStage?.call('login');

  final fields = <String, String>{
    'acao': config.actionCode,
    'txtValor': config.cpf,
    'txtSenha': config.senha,
    'cboCampo': config.fieldCode,
    'chkAdicPer': '0',
    'chkAdicIns': '0',
    'chkAdicEmb': '0',
    'LOCALIZACAO': '',
    'captchacode': captchaCookie,
    'cboLocal': config.localCode,
  };

  http.Response loginResponse;
  try {
    loginResponse = await client
        .post(
          Uri.parse(loginUrl),
          headers: buildPostHeaders(baseUrl: base, postUrl: loginUrl),
          body: fields,
        )
        .timeout(const Duration(seconds: 20));
  } on TimeoutException {
    return _failure(
      message: 'Erro login: tempo esgotado (${config.loginPath})',
      attempts: 0,
    );
  } on http.ClientException catch (error) {
    return _failure(message: 'Erro login: ${error.message}', attempts: 0);
  } catch (error) {
    return _failure(message: 'Erro login: $error', attempts: 0);
  }

  // ---------------- 3. Avaliação ----------------
  onStage?.call('avaliacao');

  final evaluation = avaliarResposta(
    statusCode: loginResponse.statusCode,
    body: loginResponse.body,
    successMarkers: config.successMarkers,
    errorMarkers: config.errorMarkers,
  );

  final status = '${loginResponse.statusCode}';
  final reason = loginResponse.reasonPhrase ?? '';

  return PostOutcome(
    result: evaluation.ok
        ? ApiResult.success(
            body: evaluation.message,
            statusCode: loginResponse.statusCode,
          )
        : ApiResult.failure(
            body: evaluation.message,
            statusCode: loginResponse.statusCode,
          ),
    status: status,
    reason: reason,
    message: evaluation.message,
    attempts: 1,
    responseBody: loginResponse.body,
  );
}

PostOutcome _failure({
  required String message,
  String status = '',
  String reason = '',
  int attempts = 1,
}) {
  return PostOutcome(
    result: ApiResult.failure(body: message),
    status: status,
    reason: reason,
    message: message,
    attempts: attempts,
    responseBody: '',
  );
}

/// Normaliza a URL base: garante esquema e remove barra final.
String normalizeBaseUrl(String url) {
  var value = url.trim();
  if (value.isEmpty) return value;
  if (!isAbsoluteUrl(value)) value = 'https://$value';
  while (value.endsWith('/')) {
    value = value.substring(0, value.length - 1);
  }
  return value;
}

/// Extrai um cookie do header Set-Cookie sem depender de jar externo.
String? extractCookie(http.Response response, String name) {
  final raw = response.headers['set-cookie'];
  if (raw == null || raw.isEmpty) return null;
  final match = RegExp('(?:^|[,\\s])${RegExp.escape(name)}=([^;,]*)').firstMatch(raw);
  final value = match?.group(1)?.trim();
  if (value == null || value.isEmpty) return null;
  return value;
}
