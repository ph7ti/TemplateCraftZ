// lib/core/store.dart
// Estado da aplicação baseado em arquivos locais: nenhuma dependência de
// plugin nativo, para eliminar a chance de crash no boot.

import 'dart:convert';
import 'dart:io';

import 'models.dart';

class AppStore {
  AppStore._();
  static final AppStore instance = AppStore._();

  /// Diretório base para os arquivos locais.
  /// Padrão: `<tmp>/nexus` (sempre gravável no Android).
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

  Future<File> _logFile() async {
    final now = DateTime.now();
    return _file('log_${now.year}_${now.month.toString().padLeft(2, '0')}.csv');
  }

  Future<void> appendLog(LogEntry entry) async {
    final file = await _logFile();
    final exists = file.existsSync();
    final buffer = StringBuffer();
    if (!exists) {
      buffer.writeln(LogEntry.csvHeaders.join(','));
    }
    buffer.writeln(entry.toMap().values.join(','));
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
      final lines = await file.readAsLines();
      for (final line in lines) {
        if (line.trim().isEmpty) continue;
        if (line.startsWith('timestamp_utc')) continue;
        final cells = line.split(',');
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
      return list
          .map((e) => Schedule.fromJson(e as Map<String, dynamic>))
          .toList();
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

  /// Executa o batimento (ou simula, com [dryRun]).
  /// Devolve uma mensagem pronta para exibir.
  Future<String> submit({bool dryRun = false}) async {
    final config = await loadConfig();
    final now = DateTime.now();

    if (!config.isValidForExecution) {
      final entry = LogEntry(
        timestampUtc: now.toUtc().toIso8601String(),
        localTime: now.toIso8601String(),
        status: 'falha',
        outcome: 'failure',
        message: 'Configuração incompleta: CPF, SENHA e URL são obrigatórios.',
        attempts: '0',
        webhookOk: 'false',
      );
      await appendLog(entry);
      return entry.message;
    }

    if (dryRun) {
      final summary = 'CPF ${_mask(config.cpf)} · ${config.targetUrl}'
          '${config.schedule.isNotEmpty ? ' · agenda ${config.schedule}' : ''}';
      await appendLog(LogEntry(
        timestampUtc: now.toUtc().toIso8601String(),
        localTime: now.toIso8601String(),
        status: 'dry-run',
        outcome: 'skipped',
        message: summary,
        attempts: '0',
        webhookOk: 'false',
      ));
      return 'Dry-run: $summary (nenhuma requisição enviada)';
    }

    final entry = LogEntry(
      timestampUtc: now.toUtc().toIso8601String(),
      localTime: now.toIso8601String(),
      status: 'pendente',
      outcome: 'pending',
      message: 'Requisição HTTP ainda não implementada nesta versão.',
      attempts: '0',
      webhookOk: 'false',
    );
    await appendLog(entry);
    return entry.message;
  }

  String _mask(String value) {
    final v = value.replaceAll(RegExp(r'\D'), '');
    if (v.length <= 3) return '*' * v.length;
    return '${v.substring(0, 3)}${'*' * (v.length - 3)}';
  }
}
