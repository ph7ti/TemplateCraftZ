// lib/core/logger.dart
// Logger CSV mensal — port de core/logger.py (sem lock, single-process).
// Schema fixo compatível: timestamp_utc, local_time, status, outcome, message, attempts, webhook_ok.

import 'dart:convert';
import 'dart:io';
import 'package:csv/csv.dart';
import 'package:path_provider/path_provider.dart';
import 'models.dart';

class Logger {
  Logger._();
  static final Logger instance = Logger._();

  Directory? _logDir;
  bool _initialized = false;

  Future<void> init() async {
    if (_initialized) return;
    final dir = await getApplicationDocumentsDirectory();
    _logDir = Directory('${dir.path}/logs');
    await _logDir!.create(recursive: true);
    _initialized = true;
  }

  /// Grava um evento no CSV do mês atual.
  Future<void> log(LogEntry entry) async {
    await init();
    final now = DateTime.now();
    final filename = 'log_${now.year}_${now.month.toString().padLeft(2, '0')}.csv';
    final file = File('${_logDir!.path}/$filename');

    final fileExists = await file.exists();
    final sink = file.openWrite(mode: FileMode.append, encoding: utf8);

    if (!fileExists) {
      // Escreve cabeçalho
      sink.write(const ListToCsvConverter().convert([LogEntry.csvHeaders]));
    }

    sink.write(const ListToCsvConverter().convert([entry.toMap().values.toList()]));
    await sink.flush();
    await sink.close();
  }

  /// Lê logs (mais recentes primeiro), opcionalmente limitado.
  Future<List<LogEntry>> read({int? limit}) async {
    await init();
    if (!_logDir!.existsSync()) return [];

    final files = _logDir!.listSync()
        .whereType<File>()
        .where((f) => f.path.endsWith('.csv'))
        .toList()
      ..sort((a, b) => a.path.compareTo(b.path)); // mais antigo primeiro

    final rows = <List<dynamic>>[];
    for (final file in files) {
      final content = await file.readAsString();
      final parsed = const CsvToListConverter(eol: '\n').convert(content, eol: '\n');
      if (parsed.isNotEmpty) {
        // Pula cabeçalho se presente
        final start = parsed.first.length == LogEntry.csvHeaders.length &&
                parsed.first[0] == 'timestamp_utc'
            ? 1
            : 0;
        rows.addAll(parsed.skip(start));
      }
    }

    // Converte para LogEntry
    final entries = rows.map((r) {
      final map = <String, String>{};
      for (var i = 0; i < LogEntry.csvHeaders.length && i < r.length; i++) {
        map[LogEntry.csvHeaders[i]] = r[i].toString();
      }
      return LogEntry.fromMap(map);
    }).toList();

    // Mais recentes primeiro
    entries.sort((a, b) => b.timestampUtc.compareTo(a.timestampUtc));

    if (limit != null && entries.length > limit) {
      return entries.take(limit).toList();
    }
    return entries;
  }
}
