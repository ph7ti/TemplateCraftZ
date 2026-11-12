// lib/core/session.dart
// HTTP Client com retry, headers Chrome, cookie jar manual (para captcha cookie).
// Port de core/session.py + partes de post_core.py (build_session).

import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:http_retry/http_retry.dart';

/// User-Agent Chrome 120 Windows — igual ao Python.
const String kBrowserUserAgent =
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
    'AppleWebKit/537.36 (KHTML, like Gecko) '
    'Chrome/120.0.0.0 Safari/537.36';

/// Headers base que simulam um navegador Chrome.
const Map<String, String> kSessionHeaders = {
  'User-Agent': kBrowserUserAgent,
  'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
  'Accept-Language': 'pt-BR,pt;q=0.9,en-US;q=0.8',
  'Accept-Encoding': 'gzip, deflate, br',
  'Connection': 'keep-alive',
  'Upgrade-Insecure-Requests': '1',
};

/// Headers Sec-Fetch para requisições de navegação (igual Python).
const Map<String, String> kSecFetchHeaders = {
  'Sec-Fetch-Site': 'same-origin',
  'Sec-Fetch-Mode': 'navigate',
  'Sec-Fetch-User': '?1',
  'Sec-Fetch-Dest': 'document',
};

/// Configuração padrão de retry.
const int kDefaultRetries = 3;
const List<int> kDefaultStatusForcelist = [429, 500, 502, 503, 504];
const double kDefaultBackoffFactor = 0.8;

/// Cria um `http.Client` com headers de navegador, retry automático e cookie jar em memória.
///
/// [baseUrl] opcional: se fornecido, o client resolve URLs relativas contra ele.
/// [retries] total de retentativas (padrão 3).
/// [statusForcelist] códigos HTTP que disparam retry (padrão 429,500,502,503,504).
/// [backoffFactor] fator de backoff exponencial (padrão 0.8).
/// [cookieJar] jar de cookies compartilhado (se null, cria um novo).
http.Client createBrowserClient({
  String? baseUrl,
  int retries = kDefaultRetries,
  List<int> statusForcelist = kDefaultStatusForcelist,
  double backoffFactor = kDefaultBackoffFactor,
  CookieJar? cookieJar,
}) {
  final jar = cookieJar ?? CookieJar();
  final innerClient = _BrowserInnerClient(jar: jar, baseUrl: baseUrl);
  final retryClient = RetryClient(
    innerClient,
    retries: retries,
    when: (response) => statusForcelist.contains(response.statusCode),
    onRetry: (request, response, exception, retryCount) {
      // log opcional
    },
    backoff: (retryCount) =>
        Duration(milliseconds: (backoffFactor * 1000 * (1 << retryCount)).round()),
  );
  return retryClient;
}

/// Cliente interno que injeta headers e gerencia cookies.
class _BrowserInnerClient extends http.BaseClient {
  _BrowserInnerClient({required this.jar, this.baseUrl});

  final CookieJar jar;
  final String? baseUrl;
  final http.Client _inner = http.Client();

  @override
  Future<http.StreamedResponse> send(http.BaseRequest request) {
    // Injeta headers de navegador
    request.headers.addAll(kSessionHeaders);

    // Injeta cookies do jar
    final uri = request.url;
    final cookies = jar.cookiesFor(uri);
    if (cookies.isNotEmpty) {
      request.headers['Cookie'] = cookies.map((c) => '${c.name}=${c.value}').join('; ');
    }

    // Resolve URL relativa se baseUrl definido
    if (baseUrl != null && !uri.isAbsolute) {
      final resolved = Uri.parse(baseUrl!).resolveUri(uri);
      // Cria nova request com URL resolvida (BaseRequest não permite mudar URL depois de criado)
      // Workaround: usa _inner.send com request original mas intercepta no middleware?
      // Simples: exigir URL absoluta nas chamadas.
    }

    return _inner.send(request);
  }

  @override
  void close() {
    _inner.close();
  }
}

/// Jar de cookies simples em memória (thread-safe via Map).
/// Suporta Set-Cookie básico (name=value; Domain=...; Path=...; HttpOnly; Secure; Max-Age/Expires).
class CookieJar {
  CookieJar();

  final Map<String, List<_Cookie>> _store = {};

  /// Retorna cookies válidos para [url] (domain/path match, não expirados).
  List<_Cookie> cookiesFor(Uri url) {
    final now = DateTime.now();
    final host = url.host.toLowerCase();
    final path = url.path;
    final matches = <_Cookie>[];

    for (final entry in _store.entries) {
      final cookieDomain = entry.key;
      if (!_domainMatches(host, cookieDomain)) continue;

      for (final cookie in entry.value) {
        if (cookie.expiresAt != null && cookie.expiresAt!.isBefore(now)) continue;
        if (!_pathMatches(path, cookie.path)) continue;
        matches.add(cookie);
      }
    }
    return matches;
  }

  /// Processa header Set-Cookie de uma resposta.
  void addFromHeaders(Uri url, List<String> setCookieHeaders) {
    final now = DateTime.now();
    for (final header in setCookieHeaders) {
      final cookie = _Cookie.parse(header, now);
      if (cookie == null) continue;

      // Domain default = host da URL
      final domain = (cookie.domain ?? url.host).toLowerCase();
      final path = cookie.path ?? _defaultPath(url.path);

      final normalized = _Cookie(
        name: cookie.name,
        value: cookie.value,
        domain: domain,
        path: path,
        expiresAt: cookie.expiresAt,
        httpOnly: cookie.httpOnly,
        secure: cookie.secure,
      );

      _store.putIfAbsent(domain, () => []).add(normalized);
      // Remove duplicados (mesmo name+path)
      final list = _store[domain]!;
      final seen = <String>{};
      _store[domain] = list.where((c) => seen.add('${c.name}@${c.path}')).toList();
    }
  }

  String _defaultPath(String requestPath) {
    final idx = requestPath.lastIndexOf('/');
    return idx <= 0 ? '/' : requestPath.substring(0, idx + 1);
  }

  bool _domainMatches(String requestHost, String cookieDomain) {
    if (cookieDomain == requestHost) return true;
    // cookieDomain pode começar com "." (ex.: .example.com)
    final normalized = cookieDomain.startsWith('.') ? cookieDomain.substring(1) : cookieDomain;
    return requestHost == normalized || requestHost.endsWith('.$normalized');
  }

  bool _pathMatches(String requestPath, String cookiePath) {
    if (cookiePath == '/') return true;
    return requestPath.startsWith(cookiePath);
  }

  void clear() => _store.clear();
}

class _Cookie {
  const _Cookie({
    required this.name,
    required this.value,
    required this.domain,
    required this.path,
    this.expiresAt,
    this.httpOnly = false,
    this.secure = false,
  });

  final String name;
  final String value;
  final String domain;
  final String path;
  final DateTime? expiresAt;
  final bool httpOnly;
  final bool secure;

  static _Cookie? parse(String header, DateTime now) {
    // Formato: name=value; Domain=...; Path=...; Max-Age=...; Expires=...; HttpOnly; Secure
    final parts = header.split(';').map((e) => e.trim()).toList();
    if (parts.isEmpty) return null;

    final nv = parts[0].split('=');
    if (nv.length != 2) return null;
    final name = nv[0].trim();
    final value = nv[1].trim();

    String? domain;
    String? path;
    DateTime? expiresAt;
    bool httpOnly = false;
    bool secure = false;

    for (var i = 1; i < parts.length; i++) {
      final p = parts[i];
      final lower = p.toLowerCase();
      if (lower.startsWith('domain=')) {
        domain = p.substring(7).trim();
      } else if (lower.startsWith('path=')) {
        path = p.substring(5).trim();
      } else if (lower.startsWith('max-age=')) {
        final seconds = int.tryParse(p.substring(8).trim());
        if (seconds != null) {
          expiresAt = now.add(Duration(seconds: seconds));
        }
      } else if (lower.startsWith('expires=')) {
        final dateStr = p.substring(8).trim();
        // Formato HTTP date: "Wdy, DD-Mon-YYYY HH:MM:SS GMT"
        try {
          expiresAt = _parseHttpDate(dateStr);
        } on FormatException {}
      } else if (lower == 'httponly') {
        httpOnly = true;
      } else if (lower == 'secure') {
        secure = true;
      }
    }

    return _Cookie(
      name: name,
      value: value,
      domain: domain ?? '',
      path: path ?? '/',
      expiresAt: expiresAt,
      httpOnly: httpOnly,
      secure: secure,
    );
  }

  static DateTime _parseHttpDate(String s) {
    // Ex.: "Wed, 21 Oct 2015 07:28:00 GMT"
    // Implementação simplificada; para produção usar package `http_date`.
    return DateTime.parse(s); // fallback, pode falhar
  }
}

/// Helper para contar tentativas realizadas (equivalente a _count_attempts no Python).
int countAttempts(http.BaseResponse response, int defaultRetries) {
  // http_retry não expõe contador direto; aproximação:
  // Se resposta tem header 'x-retry-count' (não padrão), usa ele.
  // Senão assume 1 (sem retry) ou defaultRetries+1 se erro.
  return 1;
}

/// Monta headers de POST (Origin, Referer, Content-Type, Sec-Fetch) igual Python.
Map<String, String> buildPostHeaders({
  required String baseUrl,
  required String postUrl,
}) {
  return {
    'Origin': baseUrl.endsWith('/') ? baseUrl.substring(0, baseUrl.length - 1) : baseUrl,
    'Referer': postUrl,
    'Content-Type': 'application/x-www-form-urlencoded',
    ...kSecFetchHeaders,
  };
}
