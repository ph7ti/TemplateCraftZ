// test/core/store_test.dart
// Testes do armazenamento local em arquivo.

import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

import 'package:app_android/core/models.dart';
import 'package:app_android/core/store.dart';

void main() {
  setUp(() async {
    final dir = Directory('${Directory.systemTemp.path}/nexus');
    if (dir.existsSync()) {
      await dir.delete(recursive: true);
    }
  });

  test('configuração começa vazia', () async {
    final config = await AppStore.instance.loadConfig();
    expect(config.cpf, isEmpty);
    expect(config.captchaPath, '/captcha.asp');
    expect(config.isValidForExecution, isFalse);
  });

  test('salva e recupera configuração', () async {
    const original = ConfigData(
      cpf: '12345678901',
      senha: 'segredo',
      targetUrl: 'https://ponto.exemplo.com',
      schedule: '08:45,13:00',
    );

    await AppStore.instance.saveConfig(original);
    final loaded = await AppStore.instance.loadConfig();

    expect(loaded.cpf, original.cpf);
    expect(loaded.senha, original.senha);
    expect(loaded.targetUrl, original.targetUrl);
    expect(loaded.schedule, original.schedule);
    expect(loaded.isValidForExecution, isTrue);
  });

  test('submit sem configuração grava log de falha', () async {
    final message = await AppStore.instance.submit();
    expect(message, contains('incompleta'));

    final logs = await AppStore.instance.readLogs();
    expect(logs, isNotEmpty);
    expect(logs.first.status, 'falha');
  });

  test('dry-run não envia requisição e registra log', () async {
    await AppStore.instance.saveConfig(const ConfigData(
      cpf: '12345678901',
      senha: 'x',
      targetUrl: 'https://ponto.exemplo.com',
    ));

    final message = await AppStore.instance.submit(dryRun: true);
    expect(message, contains('Dry-run'));

    final logs = await AppStore.instance.readLogs();
    expect(logs.first.status, 'dry-run');
  });

  test('agendamentos são criados, listados e removidos', () async {
    final when = DateTime.now().add(const Duration(hours: 2));
    final schedule = await AppStore.instance.addSchedule(when);

    final pending = await AppStore.instance.pendingSchedules();
    expect(pending.length, 1);
    expect(pending.first.id, schedule.id);

    final removed = await AppStore.instance.removeSchedule(schedule.id);
    expect(removed, isTrue);
    expect(await AppStore.instance.pendingSchedules(), isEmpty);
  });

  test('claimDue marca agendamentos vencidos como disparados', () async {
    final past = DateTime.now().subtract(const Duration(minutes: 5));
    await AppStore.instance.addSchedule(past);

    final claimed = await AppStore.instance.claimDue();
    expect(claimed.length, 1);
    expect(claimed.first.status, 'fired');

    expect(await AppStore.instance.pendingSchedules(), isEmpty);
  });
}
