// test/core/session_test.dart
// Testes unitários para session.dart

import 'package:flutter_test/flutter_test.dart';
import 'package:app_android/core/session.dart';
import 'package:http/http.dart' as http;
import 'package:http/retry.dart';

void main() {
  group('CookieJar', () {
    late CookieJar jar;
    final uri = Uri.parse('https://example.com/path/to/page');

    setUp(() {
      jar = CookieJar();
    });

    test('inicialmente vazio', () {
      expect(jar.cookiesFor(uri), isEmpty);
    });

    test('adiciona cookie simples via Set-Cookie', () {
      jar.addFromHeaders(uri, ['sessionid=abc123; Path=/; HttpOnly']);
      final cookies = jar.cookiesFor(uri);
      expect(cookies.length, 1);
      expect(cookies.first.name, 'sessionid');
      expect(cookies.first.value, 'abc123');
      expect(cookies.first.httpOnly, isTrue);
    });

    test('cookie com Domain explícito', () {
      jar.addFromHeaders(uri, ['token=xyz; Domain=.example.com; Path=/']);
      final cookies = jar.cookiesFor(uri);
      expect(cookies.length, 1);
      expect(cookies.first.domain, 'example.com');
    });

    test('cookie com Max-Age expira no futuro', () {
      jar.addFromHeaders(uri, ['temp=1; Max-Age=3600; Path=/']);
      final cookies = jar.cookiesFor(uri);
      expect(cookies.length, 1);
      expect(cookies.first.expiresAt, isNotNull);
      expect(cookies.first.expiresAt!.isAfter(DateTime.now()), isTrue);
    });

    test('cookie expirado não é retornado', () {
      jar.addFromHeaders(uri, ['old=1; Max-Age=0; Path=/']);
      expect(jar.cookiesFor(uri), isEmpty);
    });

    test('path matching: cookie Path=/admin não matcha /public', () {
      jar.addFromHeaders(Uri.parse('https://example.com/admin'), ['a=1; Path=/admin']);
      expect(jar.cookiesFor(Uri.parse('https://example.com/admin/page')), isNotEmpty);
      expect(jar.cookiesFor(Uri.parse('https://example.com/public')), isEmpty);
    });

    test('domain matching: .example.com matcha sub.example.com', () {
      jar.addFromHeaders(uri, ['d=1; Domain=.example.com; Path=/']);
      expect(jar.cookiesFor(Uri.parse('https://sub.example.com/')), isNotEmpty);
      expect(jar.cookiesFor(Uri.parse('https://other.com/')), isEmpty);
    });

    test('clear remove todos', () {
      jar.addFromHeaders(uri, ['a=1; Path=/']);
      jar.clear();
      expect(jar.cookiesFor(uri), isEmpty);
    });
  });

  group('buildPostHeaders', () {
    test('monta headers corretos', () {
      final headers = buildPostHeaders(
        baseUrl: 'https://site.com',
        postUrl: 'https://site.com/default.asp',
      );
      expect(headers['Origin'], 'https://site.com');
      expect(headers['Referer'], 'https://site.com/default.asp');
      expect(headers['Content-Type'], 'application/x-www-form-urlencoded');
      expect(headers['Sec-Fetch-Site'], 'same-origin');
      expect(headers['Sec-Fetch-Mode'], 'navigate');
      expect(headers['Sec-Fetch-User'], '?1');
      expect(headers['Sec-Fetch-Dest'], 'document');
    });

    test('remove trailing slash do Origin', () {
      final headers = buildPostHeaders(
        baseUrl: 'https://site.com/',
        postUrl: 'https://site.com/default.asp',
      );
      expect(headers['Origin'], 'https://site.com');
    });
  });

  group('createBrowserClient', () {
    test('retorna RetryClient com configuração padrão', () {
      final client = createBrowserClient();
      expect(client, isA<RetryClient>());
      client.close();
    });

    test('injeta User-Agent Chrome nos headers', () async {
      final client = createBrowserClient();
      final request = http.Request('GET', Uri.parse('https://example.com'));
      final streamed = await client.send(request);
      // Verifica se headers foram injetados (o RetryClient repassa para inner)
      expect(streamed.request!.headers['User-Agent'], kBrowserUserAgent);
      await streamed.stream.drain();
      client.close();
    });
  });

  group('countAttempts', () {
    test('retorna 1 por padrão (sem header customizado)', () {
      final resp = http.Response('ok', 200);
      expect(countAttempts(resp, 3), 1);
    });
  });
}
