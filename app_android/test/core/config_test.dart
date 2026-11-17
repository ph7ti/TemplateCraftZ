// test/core/config_test.dart
// Modelo de configuração: round-trip e horários derivados.

import 'package:flutter_test/flutter_test.dart';

import 'package:app_android/core/models.dart';

void main() {
  test('valores padrão', () {
    const config = ConfigData();

    expect(config.cpf, isEmpty);
    expect(config.targetUrl, kDefaultTargetUrl);
    expect(config.captchaPath, '/captcha.asp');
    expect(config.loginPath, '/default.asp');
    expect(config.localCode, '5469');
    expect(config.fieldCode, '2');
    expect(config.actionCode, '1');
    expect(config.remindersEnabled, isFalse);
    expect(config.parsedScheduleDays, {1, 2, 3, 4, 5});
    expect(config.parsedReminderDays, {1, 2, 3, 4, 5});
    expect(config.isValidForExecution, isFalse);
  });

  test('dias inválidos ou vazios caem no padrão seg-sex', () {
    expect(parseWeekdays(''), {1, 2, 3, 4, 5});
    expect(parseWeekdays('9,0,x'), {1, 2, 3, 4, 5});
    expect(parseWeekdays('6,7'), {6, 7});
    expect(parseWeekdays('1,1,3'), {1, 3});
  });

  test('rótulos dos dias', () {
    expect(weekdayLabel(1), 'Seg');
    expect(weekdayLabel(7), 'Dom');
    expect(weekdayLabel(9), '?');
  });

  test('round-trip preserva credenciais, agenda, lembretes e headers', () {
    const original = ConfigData(
      cpf: '08691131608',
      senha: '4t0m0s',
      targetUrl: 'https://agility.nexusweb.com.br',
      webhookUrl: 'https://example.com/flow',
      successMarkers: ['PontoRegistrado'],
      errorMarkers: ['CPF ou senha inválida'],
      schedule: '08:45,13:00',
      scheduleDays: '1,3,5',
      holidays: '2026-01-01',
      reminders: '08:40,12:55',
      reminderDays: '2,4',
      remindersEnabled: true,
      headerProfile: 'User-Agent: Mozilla/5.0 Teste',
    );

    final restored = ConfigData.fromMap(original.toMap());

    expect(restored.cpf, original.cpf);
    expect(restored.senha, original.senha);
    expect(restored.targetUrl, original.targetUrl);
    expect(restored.webhookUrl, original.webhookUrl);
    expect(restored.successMarkers, original.successMarkers);
    expect(restored.errorMarkers, original.errorMarkers);
    expect(restored.schedule, original.schedule);
    expect(restored.scheduleDays, original.scheduleDays);
    expect(restored.reminderDays, original.reminderDays);
    expect(restored.parsedScheduleDays, {1, 3, 5});
    expect(restored.parsedReminderDays, {2, 4});
    expect(restored.holidays, original.holidays);
    expect(restored.reminders, original.reminders);
    expect(restored.remindersEnabled, isTrue);
    expect(restored.headerProfile, original.headerProfile);
  });

  test('horários derivados', () {
    const config = ConfigData(
      schedule: '13:00,08:45',
      holidays: '2026-01-01,2026-12-25',
      reminders: '07:30,18:10',
    );

    expect(config.parsedScheduleTimes.first.hour, 8);
    expect(config.parsedScheduleTimes.length, 2);
    expect(config.parsedHolidays.length, 2);
    expect(config.parsedReminderTimes.length, 2);
    expect(config.parsedReminderTimes.last.hour, 18);
  });

  test('copyWith preserva campos não informados', () {
    const base = ConfigData(
      cpf: '1',
      reminders: '08:00',
      remindersEnabled: true,
    );

    final changed = base.copyWith(senha: 'nova');

    expect(changed.senha, 'nova');
    expect(changed.cpf, '1');
    expect(changed.reminders, '08:00');
    expect(changed.remindersEnabled, isTrue);
  });

  test('isValidForExecution exige CPF, SENHA e URL', () {
    expect(
      const ConfigData(cpf: '1', senha: '2', targetUrl: 'https://x.com')
          .isValidForExecution,
      isTrue,
    );
    expect(const ConfigData(cpf: '1').isValidForExecution, isFalse);
  });
}
