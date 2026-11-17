// lib/core/store.dart
// Estado da aplicação em arquivos locais + execução do batimento.
// Nenhum plugin nativo: além de dart:io, só package:http (Dart puro).

import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;

import 'models.dart';
import 'post_core.dart';
import 'scheduler.dart';
import 'webhook.dart';

class AppStore {
  AppStore._();
  static final AppStore instance = AppStore._();

  /// Fábrica de clientes HTTP; substituível em testes.
  http.Client Function() clientFactory = http.Client.new;

  /// Fábrica usada apenas para o webhook; substituível em testes.
  http.Client Function() webhookClientFactory = http.Client.new;

  Future<Directory> _dir() async {
    final dir = Directory('${Directory.systemTemp.path}/nexus');
    if (!dir.existsSync()) {
      await dir.create(recursive: true);
    }
    return dir;
  }

  Future<File> _file(String name) async {
    final dir = await _dir();
    return File('${dir.path}/$name');
  }

  // ------------------------- Configuração -------------------------

  Future<ConfigData> loadConfig() async {
    final file = await _file('config.json');
    if (!file.existsSync()) return const ConfigData();
    try {
      final map = jsonDecode(await file.readAsString()) as Map<String, dynamic>;
      return ConfigData.fromMap(map.map((k, v) => MapEntry(k, '$v')));
    } catch (_) {
      return const ConfigData();
    }
  }

  Future<void> saveConfig(ConfigData config) async {
    final file = await _file('config.json');
    await file.writeAsString(jsonEncode(config.toMap()));
  }

  // ------------------------- Logs -------------------------

  Future<void> appendLog(LogEntry entry) async {
    final now = DateTime.now();
    final file = await _file('log_${now.year}_${now.month.toString().padLeft(2, '0')}.csv');
    final buffer = StringBuffer();
    if (!file.existsSync()) {
      buffer.writeln(_csvEncode(LogEntry.csvHeaders));
    }
    buffer.writeln(_csvEncode(entry.toMap().values.toList()));
    await file.writeAsString(buffer.toString(), mode: FileMode.append);
  }

  Future<List<LogEntry>> readLogs({int? limit}) async {
    final dir = await _dir();
    final files = dir
        .listSync()
        .whereType<File>()
        .where((f) => f.path.contains('/log_') && f.path.endsWith('.csv'))
        .toList()
      ..sort((a, b) => a.path.compareTo(b.path));

    final entries = <LogEntry>[];
    for (final file in files) {
      for (final line in await file.readAsLines()) {
        if (line.trim().isEmpty) continue;
        if (line.startsWith('timestamp_utc')) continue;
        final cells = _csvDecode(line);
        if (cells.length < LogEntry.csvHeaders.length) continue;
        final map = <String, String>{};
        for (var i = 0; i < LogEntry.csvHeaders.length; i++) {
          map[LogEntry.csvHeaders[i]] = cells[i];
        }
        entries.add(LogEntry.fromMap(map));
      }
    }

    entries.sort((a, b) => b.timestampUtc.compareTo(a.timestampUtc));
    if (limit != null && entries.length > limit) {
      return entries.take(limit).toList();
    }
    return entries;
  }

  // ------------------------- Agendamentos -------------------------

  Future<File> _agendaFile() async => _file('agenda.json');

  Future<List<Schedule>> _allSchedules() async {
    final file = await _agendaFile();
    if (!file.existsSync()) return [];
    try {
      final list = jsonDecode(await file.readAsString()) as List<dynamic>;
      return list.map((e) => Schedule.fromJson(e as Map<String, dynamic>)).toList();
    } catch (_) {
      return [];
    }
  }

  Future<void> _writeSchedules(List<Schedule> list) async {
    final file = await _agendaFile();
    await file.writeAsString(jsonEncode(list.map((s) => s.toJson()).toList()));
  }

  Future<List<Schedule>> pendingSchedules() async {
    final all = await _allSchedules();
    return all.where((s) => s.status == 'pending').toList()
      ..sort((a, b) => a.dateTime.compareTo(b.dateTime));
  }

  Future<Schedule> addSchedule(DateTime when) async {
    final all = await _allSchedules();
    final schedule = Schedule(
      id: '${DateTime.now().microsecondsSinceEpoch}',
      dateTime: when,
      createdAt: DateTime.now(),
    );
    all.add(schedule);
    await _writeSchedules(all);
    return schedule;
  }

  Future<bool> removeSchedule(String id) async {
    final all = await _allSchedules();
    final before = all.length;
    all.removeWhere((s) => s.id == id);
    if (all.length == before) return false;
    await _writeSchedules(all);
    return true;
  }

  Future<List<Schedule>> claimDue({DateTime? now}) async {
    final reference = now ?? DateTime.now();
    final all = await _allSchedules();
    final claimed = <Schedule>[];

    for (var i = 0; i < all.length; i++) {
      final s = all[i];
      if (s.status != 'pending') continue;
      if (!s.dateTime.isAfter(reference)) {
        final updated = s.copyWith(status: 'fired', firedAt: reference);
        all[i] = updated;
        claimed.add(updated);
      }
    }

    if (claimed.isNotEmpty) await _writeSchedules(all);
    return claimed;
  }

  // ------------------------- Execução -------------------------

  /// Executa o batimento (ou apenas simula, com [dryRun]).
  /// Devolve uma mensagem pronta para exibir na tela.
  Future<String> submit({
    bool dryRun = false,
    void Function(String stage)? onStage,
  }) async {
    final config = await loadConfig();

    if (!config.isValidForExecution) {
      return _logFailure('Configuração incompleta: CPF, SENHA e URL são obrigatórios.');
    }

    if (dryRun) {
      final summary = 'CPF ${maskCpf(config.cpf)} · ${config.targetUrl}'
          '${config.schedule.isNotEmpty ? ' · agenda ${config.schedule}' : ''}';
      await _log(
        status: 'dry-run',
        outcome: 'skipped',
        message: summary,
        attempts: 0,
      );
      return 'Dry-run: $summary (nenhuma requisição enviada)';
    }

    final client = clientFactory();
    try {
      final outcome = await executarPost(
        config: config,
        client: client,
        onStage: onStage,
      );

      final ok = outcome.result.ok;
      final logOutcome = ok
          ? (outcome.confirmed ? 'success' : 'unknown')
          : 'failure';
      final detail = excerptBody(outcome.responseBody);
      final logMessage =
          detail.isEmpty ? outcome.message : '${outcome.message} | $detail';

      final webhookOk = await _notifyWebhook(
        config: config,
        outcome: outcome,
        logOutcome: logOutcome,
      );

      await _log(
        status: outcome.status,
        outcome: logOutcome,
        message: logMessage,
        attempts: outcome.attempts,
        webhookOk: webhookOk,
      );

      final webhookNote = webhookOk == null
          ? ''
          : webhookOk
              ? ' · webhook enviado'
              : ' · webhook falhou';

      if (!ok) {
        final status = outcome.status.isEmpty ? '' : ' (HTTP ${outcome.status})';
        return 'Falha: ${outcome.message}$status$webhookNote';
      }
      if (outcome.confirmed) {
        return 'Sucesso confirmado: ${outcome.message} (HTTP ${outcome.status})$webhookNote';
      }
      return 'HTTP ${outcome.status} sem marca de registro. '
          'O sistema respondeu 200, mas não confirmou o ponto.$webhookNote';
    } finally {
      client.close();
    }
  }

  /// Dispara agendamentos vencidos e a agenda recorrente.
  /// Retorna quantas execuções ocorreram.
  Future<int> runDueCheck({DateTime? now}) async {
    final reference = now ?? DateTime.now();
    final config = await loadConfig();
    if (!config.isValidForExecution) return 0;

    var fired = 0;

    // Agenda recorrente (dias úteis, dentro da tolerância de 2 minutos).
    final times = DailyTime.parse(config.schedule);
    final holidays = Holiday.parse(config.holidays);
    if (times.isNotEmpty &&
        isSelectedDay(reference, config.parsedScheduleDays, holidays)) {
      final lastRun = await _lastRun();
      final alreadyRan = lastRun != null &&
          lastRun.year == reference.year &&
          lastRun.month == reference.month &&
          lastRun.day == reference.day;

      if (!alreadyRan) {
        for (final t in times) {
          final candidate = DateTime(
            reference.year,
            reference.month,
            reference.day,
            t.hour,
            t.minute,
          );
          if (reference.difference(candidate).abs() <= const Duration(minutes: 2)) {
            await submit();
            await _setLastRun(reference);
            fired++;
            break;
          }
        }
      }
    }

    // Agendamentos pontuais (dia e hora).
    final claimed = await claimDue(now: reference);
    for (final _ in claimed) {
      await submit();
      fired++;
    }

    return fired;
  }

  Future<DateTime?> _lastRun() async {
    final file = await _file('last_run.json');
    if (!file.existsSync()) return null;
    try {
      final map = jsonDecode(await file.readAsString()) as Map<String, dynamic>;
      return DateTime.parse(map['last_run'] as String);
    } catch (_) {
      return null;
    }
  }

  Future<void> _setLastRun(DateTime when) async {
    final file = await _file('last_run.json');
    await file.writeAsString(jsonEncode({'last_run': when.toIso8601String()}));
  }

  Future<void> _log({
    required String status,
    required String outcome,
    required String message,
    required int attempts,
    bool? webhookOk,
  }) async {
    final now = DateTime.now();
    await appendLog(LogEntry(
      timestampUtc: now.toUtc().toIso8601String(),
      localTime: now.toIso8601String(),
      status: status,
      outcome: outcome,
      message: message,
      attempts: '$attempts',
      webhookOk: webhookOk == null ? '' : '$webhookOk',
    ));
  }

  /// Envia o Adaptive Card, quando há webhook configurado.
  /// Retorna null quando não há webhook.
  Future<bool?> _notifyWebhook({
    required ConfigData config,
    required PostOutcome outcome,
    required String logOutcome,
  }) async {
    if (config.webhookUrl.isEmpty) return null;

    final client = webhookClientFactory();
    try {
      final result = await sendWebhook(
        url: config.webhookUrl,
        client: client,
        payload: WebhookPayload(
          status: outcome.status.isEmpty ? '-' : outcome.status,
          reason: outcome.reason,
          outcome: logOutcome,
          message: outcome.message,
          body: excerptBody(outcome.responseBody, max: 400),
          cpfMasked: maskCpf(config.cpf),
          operation: config.actionCode,
        ),
      );
      return result.ok;
    } finally {
      client.close();
    }
  }

  Future<String> _logFailure(String message) async {
    await _log(
      status: 'falha',
      outcome: 'failure',
      message: message,
      attempts: 0,
    );
    return message;
  }

  /// CPF mascarado mantendo os três primeiros dígitos.
  String maskCpf(String value) {
    final digits = value.replaceAll(RegExp(r'\D'), '');
    if (digits.length <= 3) return '*' * digits.length;
    return '${digits.substring(0, 3)}${'*' * (digits.length - 3)}';
  }
}

/// Codifica uma linha CSV, entre aspas quando necessário.
String _csvEncode(List<String> values) {
  return values.map((value) {
    final needsQuote = value.contains(',') ||
        value.contains('"') ||
        value.contains('\n') ||
        value.contains('\r');
    final escaped = value.replaceAll('"', '""');
    return needsQuote ? '"$escaped"' : escaped;
  }).join(',');
}

/// Decodifica uma linha CSV simples, respeitando aspas.
List<String> _csvDecode(String line) {
  final out = <String>[];
  final buffer = StringBuffer();
  var inQuotes = false;

  for (var i = 0; i < line.length; i++) {
    final char = line[i];
    if (inQuotes) {
      if (char == '"') {
        if (i + 1 < line.length && line[i + 1] == '"') {
          buffer.write('"');
          i++;
        } else {
          inQuotes = false;
        }
      } else {
        buffer.write(char);
      }
    } else if (char == '"') {
      inQuotes = true;
    } else if (char == ',') {
      out.add(buffer.toString());
      buffer.clear();
    } else {
      buffer.write(char);
    }
  }

  out.add(buffer.toString());
  return out;
}
