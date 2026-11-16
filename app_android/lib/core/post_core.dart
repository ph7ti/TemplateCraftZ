// lib/core/post_core.dart
// Fluxo HTTP principal, portado de core/post_core.py:
//   GET captcha (cookie ASPCAPTCHA) -> POST login -> avaliação dos marcadores.
// Só usa dart:io/package:http — nenhum plugin de plataforma.

import 'dart:async';

import 'package:http/http.dart' as http;

import 'header_profile.dart';
import 'models.dart';
import 'session.dart';

/// Resultado detalhado de uma execução.
class PostOutcome {
  const PostOutcome({
    required this.result,
    required this.status,
    required this.reason,
    required this.message,
    required this.attempts,
    required this.responseBody,
    this.finalUrl = '',
    this.confirmed = false,
    this.captchaCookie = '',
  });

  final ApiResult result;
  final String status;
  final String reason;
  final String message;
  final int attempts;
  final String responseBody;

  /// URL final após redirecionamentos do POST.
  final String finalUrl;

  /// True apenas quando a resposta foi confirmada por marcador de sucesso
  /// (ou por marcador de erro ausente + marcador de sucesso presente).
  final bool confirmed;

  /// Valor do cookie ASPCAPTCHA capturado no GET do captcha.
  final String captchaCookie;
}

/// Marcas de sucesso do sistema de ponto real.
/// A resposta é `expecifico:PontoRegistrado-<hora>` quando o registro ocorre.
const List<String> kBuiltInSuccessMarkers = [
  'PontoRegistrado',
  'Ponto registrado',
];

/// Marcas de falha observadas no sistema real.
/// A resposta tem o formato `tipo-título-mensagem`, por exemplo
/// `2-Atenção!-CPF ou senha inválida.`
const List<String> kBuiltInErrorMarkers = [
  'CPF ou senha inválida',
  'CPF ou senha invalida',
  'Preencha todos os campos',
  'Ocorreu um erro inesperado',
];

/// True quando [body] contém algum dos [markers].
bool containsAny(String body, List<String> markers) =>
    firstMatch(body, markers) != null;

/// Primeiro marcador presente em [body], ou null.
String? firstMatch(String body, List<String> markers) {
  for (final marker in markers) {
    if (marker.isNotEmpty && body.contains(marker)) return marker;
  }
  return null;
}

/// Hora devolvida em `expecifico:PontoRegistrado-08:45`, quando presente.
String? registeredTime(String body) {
  final match = RegExp(r'PontoRegistrado-([0-9]{1,2}:[0-9]{2}(?::[0-9]{2})?)')
      .firstMatch(body);
  return match?.group(1);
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
    return _failure(
      message: 'Configuração incompleta: CPF, SENHA e URL são obrigatórios.',
      attempts: 0,
    );
  }

  final base = normalizeBaseUrl(config.targetUrl);
  final captchaUrl = joinPath(base, config.captchaPath);
  final loginUrl = joinPath(base, config.loginPath);

  // ---------------- 1. GET captcha ----------------
  onStage?.call('captcha');

  final profile = HeaderProfile.parse(config.headerProfile);

  final captcha = await _getFollowingCookies(
    client: client,
    url: Uri.parse(captchaUrl),
    headers: profile.applyTo({
      'Referer': joinPath(base, config.loginPath),
      ...kNavigationHeaders,
    }),
  );

  if (captcha?.response == null) {
    return _failure(
      message: 'Erro captcha: ${captcha?.error ?? 'falha de rede'}',
    );
  }

  final captchaResponse = captcha!.response!;
  if (captchaResponse.statusCode >= 400) {
    return _failure(
      message: 'Erro captcha: ${captchaResponse.statusCode}',
      status: '${captchaResponse.statusCode}',
      reason: captchaResponse.reasonPhrase ?? '',
    );
  }

  final captchaCookie = captcha.cookies['ASPCAPTCHA'] ?? '';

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

  final postHeaders = profile.applyTo(
    buildPostHeaders(baseUrl: base, postUrl: loginUrl),
    forPost: true,
  );
  if (captcha.cookies.isNotEmpty) {
    // O servidor espera o cookie do captcha junto com o formulário.
    postHeaders['Cookie'] = captcha.cookies.entries
        .map((entry) => '${entry.key}=${entry.value}')
        .join('; ');
  }

  http.Response loginResponse;
  try {
    loginResponse = await client
        .post(
          Uri.parse(loginUrl),
          headers: postHeaders,
          body: fields,
        )
        .timeout(const Duration(seconds: 20));
  } on TimeoutException {
    return _failure(message: 'Erro login: tempo esgotado', attempts: 0);
  } on http.ClientException catch (error) {
    return _failure(message: 'Erro login: ${error.message}', attempts: 0);
  } catch (error) {
    return _failure(message: 'Erro login: $error', attempts: 0);
  }

  // ---------------- 3. Classificação da resposta ----------------
  onStage?.call('avaliacao');

  final effectiveSuccess = [...kBuiltInSuccessMarkers, ...config.successMarkers];
  final effectiveError = [...kBuiltInErrorMarkers, ...config.errorMarkers];
  final body = loginResponse.body;
  final statusCode = loginResponse.statusCode;

  final matchedError = firstMatch(body, effectiveError);
  final matchedSuccess = firstMatch(body, effectiveSuccess);
  final httpOk = statusCode >= 200 && statusCode < 400;

  final bool ok;
  final bool confirmed;
  final String message;

  if (!httpOk) {
    ok = false;
    confirmed = false;
    message = 'Falha HTTP: status $statusCode';
  } else if (matchedError != null) {
    ok = false;
    confirmed = false;
    message = 'Sistema recusou: $matchedError';
  } else if (matchedSuccess != null) {
    ok = true;
    confirmed = true;
    final registeredAt = registeredTime(body);
    message = registeredAt == null
        ? 'Ponto registrado'
        : 'Ponto registrado às $registeredAt';
  } else {
    ok = true;
    confirmed = false;
    message = 'HTTP $statusCode sem marca de registro: não confirmado';
  }

  final status = '$statusCode';
  final reason = loginResponse.reasonPhrase ?? '';
  final finalUrl = loginResponse.request?.url.toString() ?? loginUrl;

  return PostOutcome(
    result: ok
        ? ApiResult.success(body: message, statusCode: statusCode)
        : ApiResult.failure(body: message, statusCode: statusCode),
    status: status,
    reason: reason,
    message: message,
    attempts: 1,
    responseBody: loginResponse.body,
    finalUrl: finalUrl,
    confirmed: confirmed,
    captchaCookie: captchaCookie,
  );
}

/// Resposta do captcha com os cookies coletados ao longo dos redirecionamentos.
class _CaptchaResult {
  const _CaptchaResult({this.response, this.cookies = const {}, this.error});

  final http.Response? response;
  final Map<String, String> cookies;
  final String? error;
}

/// GET seguindo redirecionamentos manualmente para não perder Set-Cookie.
Future<_CaptchaResult?> _getFollowingCookies({
  required http.Client client,
  required Uri url,
  required Map<String, String> headers,
  int maxHops = 5,
}) async {
  var current = url;
  final cookies = <String, String>{};

  try {
    for (var hop = 0; hop <= maxHops; hop++) {
      final request = http.Request('GET', current)..headers.addAll(headers);
      final streamed =
          await client.send(request).timeout(const Duration(seconds: 15));
      final response = await http.Response.fromStream(streamed);

      cookies.addAll(cookiesFrom(response));

      final location = response.headers['location'];
      final isRedirect = response.statusCode >= 300 &&
          response.statusCode < 400 &&
          location != null;
      if (!isRedirect || hop == maxHops) {
        return _CaptchaResult(response: response, cookies: cookies);
      }
      current = current.resolve(location);
    }
    return const _CaptchaResult(error: 'redirecionamentos demais');
  } on TimeoutException {
    return const _CaptchaResult(error: 'tempo esgotado');
  } on http.ClientException catch (error) {
    return _CaptchaResult(error: error.message);
  } catch (error) {
    return _CaptchaResult(error: '$error');
  }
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

/// Cookies de uma resposta, vindos de headers Set-Cookie.
Map<String, String> cookiesFrom(http.Response response) {
  final out = <String, String>{};
  final values = response.headersSplitValues['set-cookie'] ??
      const <String>[];
  for (final raw in values) {
    final first = raw.split(';').first;
    final index = first.indexOf('=');
    if (index <= 0) continue;
    final name = first.substring(0, index).trim();
    final value = first.substring(index + 1).trim();
    if (name.isNotEmpty && value.isNotEmpty) out[name] = value;
  }
  return out;
}

/// Extrai um cookie específico de uma resposta.
String? extractCookie(http.Response response, String name) =>
    cookiesFrom(response)[name];

/// Primeira linha útil do corpo, para diagnóstico no log.
String excerptBody(String body, {int max = 180}) {
  final flat = body.replaceAll(RegExp(r'\s+'), ' ').trim();
  if (flat.isEmpty) return '';
  return flat.length > max ? '${flat.substring(0, max)}…' : flat;
}
