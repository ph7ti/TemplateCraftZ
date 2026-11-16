// test/core/header_profile_test.dart
// Leitura dos headers colados pelo usuário.

import 'package:flutter_test/flutter_test.dart';

import 'package:app_android/core/header_profile.dart';

void main() {
  test('texto vazio resulta em perfil vazio', () {
    expect(HeaderProfile.parse('').isEmpty, isTrue);
    expect(HeaderProfile.parse(null).isEmpty, isTrue);
    expect(HeaderProfile.parse('   ').isEmpty, isTrue);
  });

  test('lê linhas no formato Nome: valor', () {
    final profile = HeaderProfile.parse(
      'User-Agent: Mozilla/5.0 Teste\n'
      'Accept: text/html\n'
      'Accept-Language: pt-BR,pt;q=0.9\n',
    );

    expect(profile.source, 'lines');
    expect(profile.headers['User-Agent'], 'Mozilla/5.0 Teste');
    expect(profile.userAgent, 'Mozilla/5.0 Teste');
    expect(profile.headers['Accept'], 'text/html');
    expect(profile.length, 3);
  });

  test('lê cURL com -H e --header', () {
    const curl = "curl 'https://site.com/default.asp' \\\n"
        "  -H 'User-Agent: Mozilla/5.0 Curl' \\\n"
        '  -H "Accept: */*" \\\n'
        "  --header 'Sec-Fetch-Mode: cors'";

    final profile = HeaderProfile.parse(curl);

    expect(profile.source, 'curl');
    expect(profile.headers['User-Agent'], 'Mozilla/5.0 Curl');
    expect(profile.headers['Accept'], '*/*');
    expect(profile.headers['Sec-Fetch-Mode'], 'cors');
  });

  test('lê JSON de headers', () {
    final profile = HeaderProfile.parse(
      '{"User-Agent": "Mozilla/5.0 Json", "Accept-Language": "pt-BR"}',
    );

    expect(profile.source, 'json');
    expect(profile.userAgent, 'Mozilla/5.0 Json');
    expect(profile.headers['Accept-Language'], 'pt-BR');
  });

  test('ignora linhas inválidas', () {
    final profile = HeaderProfile.parse('linha sem dois pontos\n: vazio\nUser-Agent: ok');

    expect(profile.length, 1);
    expect(profile.userAgent, 'ok');
  });

  test('nunca aplica cookie, content-length, host ou origin', () {
    final profile = HeaderProfile.parse(
      'Cookie: sessao=abc\n'
      'Content-Length: 10\n'
      'Host: site.com\n'
      'Origin: https://site.com\n'
      'User-Agent: Mozilla/5.0 X',
    );

    final applied = profile.applyTo({'User-Agent': 'antigo'});

    expect(applied['Cookie'], isNull);
    expect(applied['Content-Length'], isNull);
    expect(applied['Host'], isNull);
    expect(applied['Origin'], isNull);
    expect(applied['User-Agent'], 'Mozilla/5.0 X');
  });

  test('no POST mantém Content-Type e Referer do fluxo', () {
    final profile = HeaderProfile.parse(
      'Content-Type: multipart/form-data\n'
      'Referer: https://outro.lugar\n'
      'Accept: */*',
    );

    final applied = profile.applyTo(
      {
        'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
        'Referer': 'https://site.com/default.asp',
      },
      forPost: true,
    );

    expect(applied['Content-Type'],
        'application/x-www-form-urlencoded; charset=UTF-8');
    expect(applied['Referer'], 'https://site.com/default.asp');
    expect(applied['Accept'], '*/*');
  });

  test('aplica header com caixa diferente sem duplicar', () {
    final profile = HeaderProfile.parse('user-agent: Mozilla/5.0 minúsculo');

    final applied = profile.applyTo({'User-Agent': 'antigo'});

    expect(applied.keys.where((k) => k.toLowerCase() == 'user-agent').length, 1);
    expect(applied['user-agent'], 'Mozilla/5.0 minúsculo');
  });
}
