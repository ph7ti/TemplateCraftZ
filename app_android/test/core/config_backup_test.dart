// test/core/config_backup_test.dart
// Exportação e importação das configurações.

import 'package:flutter_test/flutter_test.dart';

import 'package:app_android/core/config_backup.dart';
import 'package:app_android/core/models.dart';

const _config = ConfigData(
  cpf: '08691131608',
  senha: '4t0m0s',
  targetUrl: 'https://agility.nexusweb.com.br',
  webhookUrl: 'https://example.com/flow',
  successMarkers: ['PontoRegistrado'],
  errorMarkers: ['CPF ou senha inválida'],
  schedule: '08:45,13:00',
  scheduleDays: '1,2,3,4,5',
  holidays: '2026-01-01',
  reminders: '08:40,12:55',
  reminderDays: '1,2,3',
  remindersEnabled: true,
  headerProfile: 'User-Agent: Mozilla/5.0 Teste',
);

void main() {
  test('exporta envelope com versão e configuração', () {
    final json = ConfigBackup.encode(_config);

    expect(json, contains('"app": "nexus-ponto"'));
    expect(json, contains('"version": 1'));
    expect(json, contains('"CPF": "08691131608"'));
    expect(json, contains('"HEADER_PROFILE"'));
  });

  test('round-trip preserva todos os campos', () {
    final restored = ConfigBackup.decode(ConfigBackup.encode(_config));

    expect(restored.cpf, _config.cpf);
    expect(restored.senha, _config.senha);
    expect(restored.targetUrl, _config.targetUrl);
    expect(restored.webhookUrl, _config.webhookUrl);
    expect(restored.successMarkers, _config.successMarkers);
    expect(restored.errorMarkers, _config.errorMarkers);
    expect(restored.schedule, _config.schedule);
    expect(restored.scheduleDays, _config.scheduleDays);
    expect(restored.holidays, _config.holidays);
    expect(restored.reminders, _config.reminders);
    expect(restored.reminderDays, _config.reminderDays);
    expect(restored.remindersEnabled, isTrue);
    expect(restored.headerProfile, _config.headerProfile);
  });

  test('aceita JSON achatado (sem envelope)', () {
    final restored = ConfigBackup.decode(
      '{"CPF": "123", "SENHA": "x", "TARGET_URL": "https://a.com", '
      '"REMINDERS": "07:00", "REMINDERS_ENABLED": "true"}',
    );

    expect(restored.cpf, '123');
    expect(restored.senha, 'x');
    expect(restored.targetUrl, 'https://a.com');
    expect(restored.reminders, '07:00');
    expect(restored.remindersEnabled, isTrue);
  });

  test('URL ausente cai no padrão', () {
    final restored = ConfigBackup.decode('{"CPF": "123"}');
    expect(restored.targetUrl, kDefaultTargetUrl);
  });

  test('JSON inválido gera erro claro', () {
    expect(
      () => ConfigBackup.decode('{nao é json}'),
      throwsA(isA<ConfigBackupException>()),
    );
  });

  test('conteúdo vazio gera erro claro', () {
    expect(
      () => ConfigBackup.decode('   '),
      throwsA(isA<ConfigBackupException>()),
    );
  });

  test('lista no topo é recusada', () {
    expect(
      () => ConfigBackup.decode('["a", "b"]'),
      throwsA(isA<ConfigBackupException>()),
    );
  });

  test('nome sugerido usa a data', () {
    expect(
      ConfigBackup.suggestedFileName(DateTime(2026, 3, 7)),
      'nexus-config-20260307.json',
    );
  });
}
