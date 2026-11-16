// lib/core/header_profile.dart
// Perfil de headers do próprio usuário, coletado do navegador dele.
// Aceita cURL ("Copy as cURL"), bloco de headers ou JSON {name: value}.
// Nunca guarda nem reaplica cookies.

/// Headers considerados seguros para reutilizar.
const Set<String> _blocked = {
  'cookie',
  'content-length',
  'host',
  'connection',
  'content-type',
  'origin',
};

class HeaderProfile {
  const HeaderProfile({required this.headers, required this.source});

  /// Headers detectados, com o nome original.
  final Map<String, String> headers;

  /// 'curl', 'json', 'lines' ou 'vazio'.
  final String source;

  bool get isEmpty => headers.isEmpty;
  int get length => headers.length;

  /// User-Agent detectado, se houver.
  String? get userAgent => _valueOf('user-agent');

  /// Accept detectado, se houver.
  String? get accept => _valueOf('accept');

  String? _valueOf(String lowerName) {
    for (final entry in headers.entries) {
      if (entry.key.toLowerCase() == lowerName) return entry.value;
    }
    return null;
  }

  static HeaderProfile empty() => const HeaderProfile(headers: {}, source: 'vazio');

  /// Interpreta o texto colado pelo usuário.
  static HeaderProfile parse(String? raw) {
    final text = (raw ?? '').trim();
    if (text.isEmpty) return empty();

    if (text.startsWith('{')) {
      final json = _parseJson(text);
      if (json.isNotEmpty) return HeaderProfile(headers: json, source: 'json');
    }

    final lower = text.toLowerCase();
    if (lower.contains('curl ') && text.contains('-H')) {
      final curl = _parseCurl(text);
      if (curl.isNotEmpty) return HeaderProfile(headers: curl, source: 'curl');
    }

    final lines = _parseLines(text);
    if (lines.isNotEmpty) return HeaderProfile(headers: lines, source: 'lines');

    return empty();
  }

  /// Aplica os headers do usuário sobre [base].
  ///
  /// [forPost] descarta headers que o fluxo de login define sozinho
  /// (Content-Type, Origin) e sempre descarta Cookie.
  Map<String, String> applyTo(Map<String, String> base, {bool forPost = false}) {
    final result = Map<String, String>.from(base);
    for (final entry in headers.entries) {
      final name = entry.key;
      final lower = name.toLowerCase();
      if (_blocked.contains(lower)) continue;
      if (forPost && (lower == 'referer')) {
        // Referer é recalculado pelo fluxo.
        continue;
      }
      // Remove versão anterior com nome diferente em caixa.
      result.removeWhere((key, _) => key.toLowerCase() == lower);
      result[name] = entry.value;
    }
    return result;
  }

  static Map<String, String> _parseJson(String text) {
    // JSON simples de headers; não usa dart:convert para seguir sem falhas
    // quando o texto tem quebras de linha.
    final out = <String, String>{};
    final regex = RegExp(r'"([^"]+)"\s*:\s*"([^"]*)"');
    for (final match in regex.allMatches(text)) {
      final name = match.group(1)!.trim();
      final value = match.group(2)!;
      if (_isUsable(name, value)) out[name] = value;
    }
    return out;
  }

  static Map<String, String> _parseCurl(String text) {
    final out = <String, String>{};
    // -H 'Name: value' e -H "Name: value"
    final shortFlag = RegExp("-H\\s+(['\"])(.*?)\\1", dotAll: true);
    for (final match in shortFlag.allMatches(text)) {
      _addLine(match.group(2)!, out);
    }
    // --header 'Name: value'
    final longFlag = RegExp("--header\\s+(['\"])(.*?)\\1", dotAll: true);
    for (final match in longFlag.allMatches(text)) {
      _addLine(match.group(2)!, out);
    }
    return out;
  }

  static Map<String, String> _parseLines(String text) {
    final out = <String, String>{};
    for (final line in text.split(RegExp(r'\r?\n'))) {
      _addLine(line, out);
    }
    return out;
  }

  static void _addLine(String line, Map<String, String> out) {
    final trimmed = line.trim();
    if (trimmed.isEmpty) return;
    final index = trimmed.indexOf(':');
    if (index <= 0) return;
    final name = trimmed.substring(0, index).trim();
    final value = trimmed.substring(index + 1).trim();
    if (_isUsable(name, value)) out[name] = value;
  }

  static bool _isUsable(String name, String value) {
    if (name.isEmpty || value.isEmpty) return false;
    if (name.contains(' ')) return false;
    if (!RegExp(r'^[A-Za-z0-9-]+$').hasMatch(name)) return false;
    return true;
  }
}
