// test/core/logger_test.dart
// Testes para logger.dart

import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:path_provider_platform_interface/path_provider_platform_interface.dart';
import 'package:plugin_platform_interface/plugin_platform_interface.dart';

import 'package:app_android/core/logger.dart';
import 'package:app_android/core/models.dart';

class MockPathProvider extends PathProviderPlatform with MockPlatformInterfaceMixin {
  MockPathProvider(this.tempDir);

  final Directory tempDir;

  @override
  Future<String?> getApplicationDocumentsPath() async => tempDir.path;
}

LogEntry _entry(String message, {String ts = '2026-01-15T12:00:00Z'}) {
  return LogEntry(
    timestampUtc: ts,
    localTime: '2026-01-15T09:00:00-03:00',
    status: 'ok',
    outcome: 'success',
    message: message,
    attempts: '1',
    webhookOk: 'true',
  );
}

void main() {
  late Directory tempDir;
  final logger = Logger.instance;

  setUp(() async {
    tempDir = await Directory.systemTemp.createTemp('logger_test_');
    PathProviderPlatform.instance = MockPathProvider(tempDir);
    logger.reset();
  });

  tearDown(() async {
    if (tempDir.existsSync()) {
      await tempDir.delete(recursive: true);
    }
    logger.reset();
  });

  test('init cria diretório logs ao gravar', () async {
    await logger.log(_entry('primeiro'));

    final logDir = Directory('${tempDir.path}/logs');
    expect(logDir.existsSync(), isTrue);
  });

  test('log escreve entrada no CSV do mês atual', () async {
    await logger.log(_entry('batido com sucesso'));

    final files = Directory('${tempDir.path}/logs')
        .listSync()
        .whereType<File>()
        .toList();
    expect(files.length, 1);

    final content = await files.first.readAsString();
    expect(content, contains('timestamp_utc'));
    expect(content, contains('batido com sucesso'));
  });

  test('read retorna entradas ordenadas (mais recente primeiro)', () async {
    final logDir = Directory('${tempDir.path}/logs');
    await logDir.create(recursive: true);
    await File('${logDir.path}/log_2025_12.csv').writeAsString(
      'timestamp_utc,local_time,status,outcome,message,attempts,webhook_ok\n'
      '2025-12-15T12:00:00Z,2025-12-15T09:00:00-03:00,ok,success,old,1,true\n',
    );

    await logger.log(_entry('new'));

    final entries = await logger.read();
    expect(entries.length, 2);
    expect(entries.first.message, 'new');
    expect(entries.last.message, 'old');
  });

  test('read com limit trunca resultado', () async {
    await logger.log(_entry('a', ts: '2026-01-15T12:00:00Z'));
    await logger.log(_entry('b', ts: '2026-01-15T13:00:00Z'));

    final limited = await logger.read(limit: 1);
    expect(limited.length, 1);
    expect(limited.first.message, 'b');
  });

  test('clear remove os CSVs', () async {
    await logger.log(_entry('a'));
    await logger.clear();
    expect(await logger.read(), isEmpty);
  });
}
