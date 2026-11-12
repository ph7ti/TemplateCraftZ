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

  /// Diretório de logs (para testes/inspeção).
  Directory? get logDir => _logDir;

  /// Reseta o diretório em cache (usado em testes).
  void reset() => _logDir = null;

  Future<Directory> _ensureDir() async {
    final cached = _logDir;
    if (cached != null && cached.existsSync()) return cached;

    final base = await getApplicationDocumentsDirectory();
    final dir = Directory('${base.path}/logs');
    if (!dir.existsSync()) {
      await dir.create(recursive: true);
    }
    _logDir = dir;
    return dir;
  }

  /// Grava um evento no CSV do mês atual.
  Future<void> log(LogEntry entry) async {
    final dir = await _ensureDir();
    final now = DateTime.now();
    final filename = 'log_${now.year}_${now.month.toString().padLeft(2, '0')}.csv';
    final file = File('${dir.path}/$filename');

    final fileExists = await file.exists();
    final sink = file.openWrite(mode: FileMode.append, encoding: utf8);

    // Cada entrada em uma linha independente, terminada com \n.
    if (!fileExists) {
      sink.write('${LogEntry.csvHeaders.join(',')}\n');
    }
    sink.write('${entry.toMap().values.join(',')}\n');
    await sink.flush();
    await sink.close();
  }

  /// Lê logs (mais recentes primeiro), opcionalmente limitado.
  Future<List<LogEntry>> read({int? limit}) async {
    final dir = await _ensureDir();
    final files = dir
        .listSync()
        .whereType<File>()
        .where((f) => f.path.endsWith('.csv'))
        .toList()
      ..sort((a, b) => a.path.compareTo(b.path)); // mais antigo primeiro

    final rows = <List<dynamic>>[];
    for (final file in files) {
      final content = await file.readAsString();
      if (content.trim().isEmpty) continue;
      final parsed = const CsvToListConverter(eol: '\n').convert(content, eol: '\n');
      if (parsed.isEmpty) continue;

      final isHeader = parsed.first.isNotEmpty &&
          parsed.first.first.toString() == LogEntry.csvHeaders.first;
      rows.addAll(isHeader ? parsed.skip(1) : parsed);
    }

    final entries = <LogEntry>[];
    for (final r in rows) {
      if (r.length < LogEntry.csvHeaders.length) continue;
      final map = <String, String>{};
      for (var i = 0; i < LogEntry.csvHeaders.length; i++) {
        map[LogEntry.csvHeaders[i]] = r[i].toString().trim();
      }
      entries.add(LogEntry.fromMap(map));
    }

    entries.sort((a, b) => b.timestampUtc.compareTo(a.timestampUtc));

    if (limit != null && entries.length > limit) {
      return entries.take(limit).toList();
    }
    return entries;
  }

  /// Remove todos os CSVs de log.
  Future<void> clear() async {
    final dir = await _ensureDir();
    for (final f in dir.listSync().whereType<File>()) {
      if (f.path.endsWith('.csv')) {
        await f.delete();
      }
    }
  }
}
