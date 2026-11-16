// test/core/store_test.dart
// Armazenamento em arquivo + execução com HTTP simulado.

import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'package:app_android/core/models.dart';
import 'package:app_android/core/store.dart';

void main() {
  final store = AppStore.instance;

  setUp(() async {
    final dir = Directory('${Directory.systemTemp.path}/nexus');
    if (dir.existsSync()) {
      await dir.delete(recursive: true);
    }
    store.clientFactory = http.Client.new;
    store.webhookClientFactory = http.Client.new;
  });

  group('configuração', () {
    test('começa vazia', () async {
      final config = await store.loadConfig();
      expect(config.cpf, isEmpty);
      expect(config.captchaPath, '/captcha.asp');
      expect(config.isValidForExecution, isFalse);
    });

    test('salva e recupera', () async {
      const original = ConfigData(
        cpf: '12345678901',
        senha: 'segredo',
        targetUrl: 'https://ponto.exemplo.com',
        schedule: '08:45,13:00',
      );
      await store.saveConfig(original);
      final loaded = await store.loadConfig();

      expect(loaded.cpf, original.cpf);
      expect(loaded.senha, original.senha);
      expect(loaded.targetUrl, original.targetUrl);
      expect(loaded.schedule, original.schedule);
    });
  });

  group('submit', () {
    test('sem configuração grava falha', () async {
      final message = await store.submit();
      expect(message, contains('incompleta'));

      final logs = await store.readLogs();
      expect(logs.first.status, 'falha');
      expect(logs.first.attempts, '0');
    });

    test('dry-run não chama a rede', () async {
      await store.saveConfig(const ConfigData(
        cpf: '12345678901',
        senha: 'x',
        targetUrl: 'https://ponto.exemplo.com',
      ));
      var called = false;
      store.clientFactory = () => MockClient((request) async {
            called = true;
            return http.Response('', 200);
          });

      final message = await store.submit(dryRun: true);

      expect(called, isFalse);
      expect(message, contains('Dry-run'));
      final logs = await store.readLogs();
      expect(logs.first.status, 'dry-run');
    });

    test('registra status e mantém não confirmado sem marcadores', () async {
      await store.saveConfig(const ConfigData(
        cpf: '12345678901',
        senha: 'x',
        targetUrl: 'https://ponto.exemplo.com',
      ));
      store.clientFactory = () => MockClient((request) async {
            if (request.method == 'GET') return http.Response('', 200);
            return http.Response('registrado com sucesso', 200);
          });

      final message = await store.submit();

      expect(message, contains('sem marca de registro'));
      final logs = await store.readLogs();
      expect(logs.first.status, '200');
      expect(logs.first.outcome, 'unknown');
      expect(logs.first.attempts, '1');
    });

    test('confirma quando o marcador de sucesso aparece', () async {
      await store.saveConfig(const ConfigData(
        cpf: '12345678901',
        senha: 'x',
        targetUrl: 'https://ponto.exemplo.com',
        successMarkers: ['Registro efetuado'],
        errorMarkers: ['inválido'],
      ));
      store.clientFactory = () => MockClient((request) async {
            if (request.method == 'GET') return http.Response('', 200);
            return http.Response('<p>Registro efetuado</p>', 200);
          });

      final message = await store.submit();

      expect(message, contains('Sucesso confirmado'));
      final logs = await store.readLogs();
      expect(logs.first.outcome, 'success');
    });

    test('envia webhook e grava o resultado', () async {
      await store.saveConfig(const ConfigData(
        cpf: '12345678901',
        senha: 'x',
        targetUrl: 'https://ponto.exemplo.com',
        webhookUrl: 'https://example.com/flow',
      ));
      store.clientFactory = () => MockClient((request) async {
            if (request.method == 'GET') return http.Response('', 200);
            return http.Response('expecifico:PontoRegistrado-08:45', 200);
          });
      var webhookCalls = 0;
      store.webhookClientFactory = () => MockClient((request) async {
            webhookCalls++;
            expect(request.headers['Content-Type'], contains('application/json'));
            return http.Response('', 202);
          });

      final message = await store.submit();

      expect(webhookCalls, 1);
      expect(message, contains('webhook enviado'));
      final logs = await store.readLogs();
      expect(logs.first.webhookOk, 'true');
      expect(logs.first.outcome, 'success');
    });

    test('falha do webhook não muda o resultado do ponto', () async {
      await store.saveConfig(const ConfigData(
        cpf: '12345678901',
        senha: 'x',
        targetUrl: 'https://ponto.exemplo.com',
        webhookUrl: 'https://example.com/flow',
      ));
      store.clientFactory = () => MockClient((request) async {
            if (request.method == 'GET') return http.Response('', 200);
            return http.Response('expecifico:PontoRegistrado-08:45', 200);
          });
      store.webhookClientFactory =
          () => MockClient((request) async => http.Response('erro', 500));

      final message = await store.submit();

      expect(message, contains('webhook falhou'));
      final logs = await store.readLogs();
      expect(logs.first.outcome, 'success');
      expect(logs.first.webhookOk, 'false');
    });

    test('falha de rede é registrada', () async {
      await store.saveConfig(const ConfigData(
        cpf: '12345678901',
        senha: 'x',
        targetUrl: 'https://ponto.exemplo.com',
      ));
      store.clientFactory = () => MockClient((request) async {
            throw http.ClientException('sem conexão');
          });

      final message = await store.submit();

      expect(message, contains('sem conexão'));
      final logs = await store.readLogs();
      expect(logs.first.outcome, 'failure');
    });
  });

  group('agendamentos', () {
    test('cria, lista e remove', () async {
      final when = DateTime.now().add(const Duration(hours: 2));
      final schedule = await store.addSchedule(when);

      final pending = await store.pendingSchedules();
      expect(pending.length, 1);
      expect(pending.first.id, schedule.id);

      expect(await store.removeSchedule(schedule.id), isTrue);
      expect(await store.pendingSchedules(), isEmpty);
    });

    test('claimDue marca vencidos como disparados', () async {
      await store.addSchedule(DateTime.now().subtract(const Duration(minutes: 5)));

      final claimed = await store.claimDue();
      expect(claimed.length, 1);
      expect(claimed.first.status, 'fired');
      expect(await store.pendingSchedules(), isEmpty);
    });
  });

  group('runDueCheck', () {
    test('executa agendamento vencido', () async {
      await store.saveConfig(const ConfigData(
        cpf: '12345678901',
        senha: 'x',
        targetUrl: 'https://ponto.exemplo.com',
      ));
      store.clientFactory = () => MockClient((request) async {
            if (request.method == 'GET') return http.Response('', 200);
            return http.Response('ok', 200);
          });
      await store.addSchedule(DateTime.now().subtract(const Duration(minutes: 1)));

      final fired = await store.runDueCheck();

      expect(fired, 1);
      final logs = await store.readLogs();
      expect(logs.first.status, '200');
      expect(logs.first.outcome, 'unknown');
    });

    test('não executa quando a configuração está incompleta', () async {
      await store.addSchedule(DateTime.now().subtract(const Duration(minutes: 1)));
      expect(await store.runDueCheck(), 0);
    });
  });
}
