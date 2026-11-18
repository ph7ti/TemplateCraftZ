// lib/core/config_backup.dart
// Exportação e importação das configurações em JSON.
// Serve para restaurar tudo após reinstalar o app.

import 'dart:convert';

import 'models.dart';

/// Versão do formato de backup.
const int kConfigBackupVersion = 1;

/// Identificador do arquivo gerado.
const String kConfigBackupApp = 'nexus-ponto';

class ConfigBackupException implements Exception {
  ConfigBackupException(this.message);

  final String message;

  @override
  String toString() => message;
}

class ConfigBackup {
  ConfigBackup._();

  /// Gera o JSON completo da configuração.
  static String encode(ConfigData config) {
    final payload = <String, dynamic>{
      'app': kConfigBackupApp,
      'version': kConfigBackupVersion,
      'exported_at': DateTime.now().toUtc().toIso8601String(),
      'config': config.toMap(),
    };
    return const JsonEncoder.withIndent('  ').convert(payload);
  }

  /// Nome sugerido do arquivo.
  static String suggestedFileName([DateTime? now]) {
    final when = now ?? DateTime.now();
    final date = '${when.year}'
        '${when.month.toString().padLeft(2, '0')}'
        '${when.day.toString().padLeft(2, '0')}';
    return 'nexus-config-$date.json';
  }

  /// Lê o JSON exportado e devolve a configuração.
  ///
  /// Aceita o formato com envelope (`{"config": {...}}`) e também um mapa
  /// direto de chaves, para não perder backups antigos ou editados à mão.
  static ConfigData decode(String raw) {
    final text = raw.trim();
    if (text.isEmpty) {
      throw ConfigBackupException('Conteúdo vazio.');
    }

    dynamic decoded;
    try {
      decoded = jsonDecode(text);
    } on FormatException {
      throw ConfigBackupException('JSON inválido.');
    }

    if (decoded is! Map) {
      throw ConfigBackupException('O backup precisa ser um objeto JSON.');
    }

    final map = <String, String>{};

    final envelope = decoded['config'];
    if (envelope is Map) {
      for (final entry in envelope.entries) {
        map['${entry.key}'] = '${entry.value ?? ''}';
      }
    } else {
      for (final entry in decoded.entries) {
        final key = '${entry.key}';
        if (key == 'app' || key == 'version' || key == 'exported_at') continue;
        map[key] = '${entry.value ?? ''}';
      }
    }

    if (map.isEmpty) {
      throw ConfigBackupException('Nenhuma configuração encontrada no arquivo.');
    }

    return ConfigData.fromMap(map);
  }
}
