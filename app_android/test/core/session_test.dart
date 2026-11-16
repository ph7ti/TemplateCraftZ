// test/core/session_test.dart
// Headers de navegador (paridade com o projeto Python) e do XHR de login.

import 'package:flutter_test/flutter_test.dart';

import 'package:app_android/core/session.dart';

void main() {
  test('user-agent simula Chrome', () {
    expect(kBrowserUserAgent, contains('Chrome/'));
    expect(kSessionHeaders['User-Agent'], kBrowserUserAgent);
  });

  test('headers de navegação mantêm Accept do projeto Python', () {
    expect(kSessionHeaders['Accept'], kNavigationAccept);
    expect(kSessionHeaders['Accept-Language'], contains('pt-BR'));
    expect(kNavigationHeaders['Sec-Fetch-Dest'], 'image');
  });

  test('headers de POST imitam o XHR do site', () {
    final headers = buildPostHeaders(
      baseUrl: 'https://site.com/',
      postUrl: 'https://site.com/default.asp',
    );
    expect(headers['Origin'], 'https://site.com');
    expect(headers['Referer'], 'https://site.com/default.asp');
    expect(headers['Content-Type'],
        'application/x-www-form-urlencoded; charset=UTF-8');
    expect(headers['X-Requested-With'], 'XMLHttpRequest');
    expect(headers['Accept'], '*/*');
    expect(headers['Sec-Fetch-Mode'], 'cors');
    expect(headers['Sec-Fetch-Dest'], 'empty');
    expect(headers['User-Agent'], kBrowserUserAgent);
    expect(headers['Accept-Language'], contains('pt-BR'));
  });

  test('URL absoluta é preservada', () {
    expect(isAbsoluteUrl('https://a.com'), isTrue);
    expect(isAbsoluteUrl('/captcha.asp'), isFalse);
  });

  test('concatena caminho com barra inicial', () {
    expect(joinPath('https://a.com/', 'captcha.asp'), 'https://a.com/captcha.asp');
    expect(joinPath('https://a.com', '/default.asp'), 'https://a.com/default.asp');
  });
}
