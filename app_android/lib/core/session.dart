// lib/core/session.dart
// Utilidades de requisição: headers de navegador (paridade com o projeto
// Python) e montagem de URL. Sem dependências externas.

/// User-Agent Chrome usado pelo app web original.
const String kBrowserUserAgent =
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
    'AppleWebKit/537.36 (KHTML, like Gecko) '
    'Chrome/120.0.0.0 Safari/537.36';

/// Accept de navegação (mesmo valor do projeto Python).
const String kNavigationAccept =
    'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8';

/// Headers base comuns a todas as requisições.
/// `Accept-Encoding` e `Connection` ficam a cargo do HttpClient do Dart,
/// que negocia e descomprime automaticamente (equivalente ao requests).
const Map<String, String> kSessionHeaders = {
  'User-Agent': kBrowserUserAgent,
  'Accept': kNavigationAccept,
  'Accept-Language': 'pt-BR,pt;q=0.9,en-US;q=0.8',
  'Upgrade-Insecure-Requests': '1',
};

/// Headers de navegação usados no GET do captcha.
/// O navegador busca a imagem com Sec-Fetch-Dest: image.
const Map<String, String> kNavigationHeaders = {
  ...kSessionHeaders,
  'Sec-Fetch-Site': 'same-origin',
  'Sec-Fetch-Mode': 'no-cors',
  'Sec-Fetch-Dest': 'image',
};

/// Headers de XHR, iguais aos enviados pelo jQuery do site no POST.
const Map<String, String> kXhrHeaders = {
  'Accept': '*/*',
  'Sec-Fetch-Site': 'same-origin',
  'Sec-Fetch-Mode': 'cors',
  'Sec-Fetch-Dest': 'empty',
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

/// Headers completos do POST de login (XHR, como o site faz).
/// Inclui User-Agent e Accept-Language porque o cliente HTTP do Dart enviaria
/// "Dart/x.y" por padrão — assinatura típica de bot.
Map<String, String> buildPostHeaders({
  required String baseUrl,
  required String postUrl,
}) {
  final origin = baseUrl.endsWith('/') ? baseUrl.substring(0, baseUrl.length - 1) : baseUrl;
  return {
    'User-Agent': kBrowserUserAgent,
    'Accept-Language': 'pt-BR,pt;q=0.9,en-US;q=0.8',
    'Upgrade-Insecure-Requests': '1',
    'Origin': origin,
    'Referer': postUrl,
    'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
    'X-Requested-With': 'XMLHttpRequest',
    ...kXhrHeaders,
  };
}
