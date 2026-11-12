// test/core/session_test.dart
// Headers de navegador e montagem de requisição POST.

import 'package:flutter_test/flutter_test.dart';

import 'package:app_android/core/session.dart';

void main() {
  test('user-agent simula Chrome', () {
    expect(kBrowserUserAgent, contains('Chrome/'));
    expect(kSessionHeaders['User-Agent'], kBrowserUserAgent);
  });

  test('headers de POST incluem Origin e Referer', () {
    final headers = buildPostHeaders(
      baseUrl: 'https://site.com/',
      postUrl: 'https://site.com/default.asp',
    );
    expect(headers['Origin'], 'https://site.com');
    expect(headers['Referer'], 'https://site.com/default.asp');
    expect(headers['Content-Type'], 'application/x-www-form-urlencoded');
    expect(headers['Sec-Fetch-Mode'], 'navigate');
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
