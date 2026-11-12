// lib/core/validation.dart
// Port direto de core/validation.py — funções puras, testáveis, sem dependências externas.

/// Converte string separada por vírgula em lista de substrings (sem vazios).
/// Equivalente a `parse_markers` no Python.
List<String> parseMarkers(String? value) {
  if (value == null || value.isEmpty) return const [];
  return value
      .split(',')
      .map((e) => e.trim())
      .where((e) => e.isNotEmpty)
      .toList();
}

/// Avalia se o apontamento foi efetivado de fato.
/// Equivalente a `avaliar_resposta` no Python.
///
/// Regras (D1):
///   1. statusCode >= 400 é sempre falha.
///   2. Se [successMarkers] não vazio, o corpo DEVE conter ao menos um marcador de sucesso; caso contrário, falha.
///   3. Se [errorMarkers] não vazio, qualquer ocorrência de marcador de erro torna o resultado falha (prevalece sobre sucesso).
///   4. Sem marcadores configurados, fallback para status 2xx/3xx.
///
/// Retorna (sucesso: bool, mensagem: String).
ValidationResult avaliarResposta({
  required int? statusCode,
  required String body,
  List<String> successMarkers = const [],
  List<String> errorMarkers = const [],
}) {
  final normalizedBody = body;

  // 1. Status HTTP >= 400 -> falha imediata
  if (statusCode != null && statusCode >= 400) {
    return ValidationResult(
      ok: false,
      message: 'Falha HTTP: status $statusCode',
    );
  }

  // 2. Marcadores de erro têm precedência
  for (final marker in errorMarkers) {
    if (normalizedBody.contains(marker)) {
      return ValidationResult(
        ok: false,
        message: 'Marcador de erro detectado: ${_quote(marker)}',
      );
    }
  }

  // 3. Se há marcadores de sucesso configurados, exige ao menos um
  if (successMarkers.isNotEmpty) {
    for (final marker in successMarkers) {
      if (normalizedBody.contains(marker)) {
        return ValidationResult(
          ok: true,
          message: 'Status ${statusCode ?? '?'} - marcador de sucesso detectado',
        );
      }
    }
    return ValidationResult(
      ok: false,
      message: 'Marcador de sucesso não encontrado na resposta',
    );
  }

  // 4. Fallback: status 2xx/3xx = sucesso
  if (statusCode != null && statusCode >= 200 && statusCode < 400) {
    return ValidationResult(
      ok: true,
      message: 'Status $statusCode',
    );
  }

  return ValidationResult(
    ok: false,
    message: 'Status ${statusCode ?? 'desconhecido'}',
  );
}

/// Resultado da avaliação (imutável).
class ValidationResult {
  const ValidationResult({required this.ok, required this.message});

  final bool ok;
  final String message;

  @override
  String toString() => 'ValidationResult(ok: $ok, message: $message)';

  @override
  bool operator ==(Object other) =>
      identical(this, other) ||
      other is ValidationResult && ok == other.ok && message == other.message;

  @override
  int get hashCode => Object.hash(ok, message);
}

String _quote(String s) => "'$s'";
