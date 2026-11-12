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

void main() {
  late Directory tempDir;
  late MockPathProvider mockProvider;

  setUp(() async {
    tempDir = await Directory.systemTemp.createTemp('logger_test_');
    mockProvider = MockPathProvider(tempDir);
    PathProviderPlatform.instance = mockProvider;
  });

  tearDown(() async {
    await tempDir.delete(recursive: true);
    PathProviderPlatform.instance = _OriginalPathProvider();
  });

  test('init cria diretório logs', () async {
    final logger = Logger.instance;
    await logger.init();
    final logDir = Directory('${tempDir.path}/logs');
    expect(await logDir.exists(), isTrue);
  });

  test('log escreve entrada no CSV do mês atual', () async {
    final logger = Logger.instance;
    await logger.init();

    final entry = LogEntry(
      timestampUtc: '2026-01-15T12:00:00Z',
      localTime: '2026-01-15T09:00:00-03:00',
      status: 'ok',
      outcome: 'success',
      message: 'batido com sucesso',
      attempts: '1',
      webhookOk: 'true',
    );

    await logger.log(entry);

    final files = tempDir.listSync(recursive: true).whereType<File>().toList();
    expect(files.length, 1);
    final content = await files.first.readAsString();
    expect(content, contains('timestamp_utc'));
    expect(content, contains('2026-01-15T12:00:00Z'));
    expect(content, contains('batido com sucesso'));
  });

  test('read retorna entradas ordenadas (mais recente primeiro)', () async {
    final logger = Logger.instance;
    await logger.init();

    // Escreve duas entradas em arquivos de meses diferentes (simula meses)
    // Como o logger usa mês atual, forçamos escrevendo direto no arquivo do mês anterior
    final logDir = Directory('${tempDir.path}/logs');
    final lastMonth = File('${logDir.path}/log_2025_12.csv');
    await lastMonth.writeAsString(
      'timestamp_utc,local_time,status,outcome,message,attempts,webhook_ok\n'
      '2025-12-15T12:00:00Z,2025-12-15T09:00:00-03:00,ok,success,old,1,true\n',
    );

    // Log do mês atual
    await logger.log(LogEntry(
      timestampUtc: '2026-01-15T12:00:00Z',
      localTime: '2026-01-15T09:00:00-03:00',
      status: 'ok',
      outcome: 'success',
      message: 'new',
      attempts: '1',
      webhookOk: 'true',
    ));

    final entries = await logger.read();
    expect(entries.length, 2);
    // Mais recente primeiro
    expect(entries.first.message, 'new');
    expect(entries.last.message, 'old');
  });

  test('read com limit trunca resultado', () async {
    final logger = Logger.instance;
    await logger.init();
    await logger.log(LogEntry(
      timestampUtc: '2026-01-15T12:00:00Z',
      localTime: '2026-01-15T09:00:00-03:00',
      status: 'ok',
      outcome: 'success',
      message: 'a',
      attempts: '1',
      webhookOk: 'true',
    ));
    await logger.log(LogEntry(
      timestampUtc: '2026-01-15T13:00:00Z',
      localTime: '2026-01-15T10:00:00-03:00',
      status: 'ok',
      outcome: 'success',
      message: 'b',
      attempts: '1',
      webhookOk: 'true',
    ));

    final limited = await logger.read(limit: 1);
    expect(limited.length, 1);
    expect(limited.first.message, 'b'); // mais recente
  });
}

class _OriginalPathProvider extends PathProviderPlatform with MockPlatformInterfaceMixin {
  @override
  Future<String?> getApplicationDocumentsPath() async {
    throw UnimplementedError();
  }
}
