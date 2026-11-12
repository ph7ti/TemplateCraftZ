// lib/core/session.dart
// Utilidades de requisição: headers de navegador e montagem de URL.
// Sem dependências externas — o cliente HTTP entra na etapa de recursos.

/// User-Agent Chrome usado pelo app web original.
const String kBrowserUserAgent =
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
    'AppleWebKit/537.36 (KHTML, like Gecko) '
    'Chrome/120.0.0.0 Safari/537.36';

/// Headers base que simulam um navegador.
const Map<String, String> kSessionHeaders = {
  'User-Agent': kBrowserUserAgent,
  'Accept':
      'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
  'Accept-Language': 'pt-BR,pt;q=0.9,en-US;q=0.8',
  'Upgrade-Insecure-Requests': '1',
};

/// Headers Sec-Fetch de navegação.
const Map<String, String> kSecFetchHeaders = {
  'Sec-Fetch-Site': 'same-origin',
  'Sec-Fetch-Mode': 'navigate',
  'Sec-Fetch-User': '?1',
  'Sec-Fetch-Dest': 'document',
};

/// True quando [url] já tem esquema http/https.
bool isAbsoluteUrl(String url) =>
    url.startsWith('http://') || url.startsWith('https://');

/// Junta a URL base a um caminho, garantindo barra inicial.
String joinPath(String base, String path) {
  final normalized = path.startsWith('/') ? path : '/$path';
  final trimmedBase = base.endsWith('/') ? base.substring(0, base.length - 1) : base;
  return '$trimmedBase$normalized';
}

/// Headers completos do POST de login.
Map<String, String> buildPostHeaders({
  required String baseUrl,
  required String postUrl,
}) {
  final origin = baseUrl.endsWith('/') ? baseUrl.substring(0, baseUrl.length - 1) : baseUrl;
  return {
    'Origin': origin,
    'Referer': postUrl,
    'Content-Type': 'application/x-www-form-urlencoded',
    ...kSecFetchHeaders,
  };
}
