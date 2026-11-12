// test/core/config_test.dart
// Testes para config.dart (persistência via SharedPreferences).
// FlutterSecureStorage não é exercitado aqui: depende do keystore do Android.

import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:app_android/core/models.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() {
    SharedPreferences.setMockInitialValues({});
  });

  test('ConfigData.fromMap aplica defaults de campos opcionais', () {
    final config = ConfigData.fromMap(const {});

    expect(config.cpf, '');
    expect(config.senha, '');
    expect(config.targetUrl, '');
    expect(config.captchaPath, '/captcha.asp');
    expect(config.loginPath, '/default.asp');
    expect(config.localCode, '5469');
    expect(config.fieldCode, '2');
    expect(config.actionCode, '1');
  });

  test('ConfigData round-trip via toMap/fromMap', () {
    const original = ConfigData(
      cpf: '12345678901',
      senha: 'senha123',
      targetUrl: 'https://ponto.exemplo.com',
      webhookUrl: 'https://webhook.exemplo.com',
      successMarkers: ['sucesso', 'ok'],
      errorMarkers: ['erro'],
      schedule: '08:45,13:00',
      holidays: '2026-01-01',
    );

    final restored = ConfigData.fromMap(original.toMap());

    expect(restored.cpf, original.cpf);
    expect(restored.senha, original.senha);
    expect(restored.targetUrl, original.targetUrl);
    expect(restored.webhookUrl, original.webhookUrl);
    expect(restored.successMarkers, original.successMarkers);
    expect(restored.errorMarkers, original.errorMarkers);
    expect(restored.schedule, original.schedule);
    expect(restored.holidays, original.holidays);
  });

  test('isValidForExecution exige CPF, SENHA e URL', () {
    expect(const ConfigData().isValidForExecution, isFalse);
    expect(
      const ConfigData(cpf: '1', senha: '', targetUrl: 'https://x.com').isValidForExecution,
      isFalse,
    );
    expect(
      const ConfigData(cpf: '1', senha: '2', targetUrl: 'https://x.com').isValidForExecution,
      isTrue,
    );
  });

  test('copyWith altera apenas os campos informados', () {
    const base = ConfigData(cpf: '111', senha: '222', targetUrl: 'https://a.com');
    final updated = base.copyWith(cpf: '333');

    expect(updated.cpf, '333');
    expect(updated.senha, '222');
    expect(updated.targetUrl, 'https://a.com');
  });

  test('parsedScheduleTimes e parsedHolidays convertem strings', () {
    const config = ConfigData(
      schedule: '13:00,08:45',
      holidays: '2026-01-01,2026-12-25',
    );

    expect(config.parsedScheduleTimes.first.hour, 8);
    expect(config.parsedScheduleTimes.length, 2);
    expect(config.parsedHolidays.length, 2);
  });
}
