// test/core/config_test.dart
// Testes para config.dart

import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:app_android/core/config.dart';
import 'package:app_android/core/models.dart';

void main() {
  setUp(() {
    SharedPreferences.setMockInitialValues({});
  });

  test('load retorna ConfigData com defaults quando vazio', () async {
    final service = ConfigService.instance;
    final config = await service.load();

    expect(config.cpf, '');
    expect(config.senha, '');
    expect(config.targetUrl, '');
    expect(config.captchaPath, '/captcha.asp');
    expect(config.loginPath, '/default.asp');
    expect(config.localCode, '5469');
    expect(config.fieldCode, '2');
    expect(config.actionCode, '1');
  });

  test('save e load persistem valores', () async {
    final service = ConfigService.instance;
    final config = ConfigData(
      cpf: '12345678901',
      senha: 'senha123',
      targetUrl: 'https://ponto.exemplo.com',
      webhookUrl: 'https://webhook.exemplo.com',
      successMarkers: ['sucesso', 'ok'],
      errorMarkers: ['erro', 'falha'],
      schedule: '08:45,13:00',
      holidays: '2026-01-01',
    );

    await service.save(config);
    final loaded = await service.load();

    expect(loaded.cpf, config.cpf);
    expect(loaded.senha, config.senha);
    expect(loaded.targetUrl, config.targetUrl);
    expect(loaded.webhookUrl, config.webhookUrl);
    expect(loaded.successMarkers, config.successMarkers);
    expect(loaded.errorMarkers, config.errorMarkers);
    expect(loaded.schedule, config.schedule);
    expect(loaded.holidays, config.holidays);
  });

  test('isConfigured retorna true se campos obrigatórios preenchidos', () async {
    final service = ConfigService.instance;
    await service.save(ConfigData(
      cpf: '123',
      senha: '123',
      targetUrl: 'https://x.com',
    ));
    expect(await service.isConfigured, isTrue);
  });

  test('isConfigured retorna false se faltar campo obrigatório', () async {
    final service = ConfigService.instance;
    await service.clear();
    expect(await service.isConfigured, isFalse);
  });

  test('updateField atualiza campo individual', () async {
    final service = ConfigService.instance;
    await service.save(ConfigData(cpf: '111', senha: '222', targetUrl: 'https://a.com'));
    await service.updateField('CPF', '33344455566');
    final loaded = await service.load();
    expect(loaded.cpf, '33344455566');
  });

  test('clear remove tudo', () async {
    final service = ConfigService.instance;
    await service.save(ConfigData(cpf: '123', senha: '123', targetUrl: 'https://x.com'));
    await service.clear();
    final loaded = await service.load();
    expect(loaded.cpf, '');
    expect(loaded.senha, '');
    expect(loaded.targetUrl, '');
  });
}
