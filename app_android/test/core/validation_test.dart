// test/core/validation_test.dart
// Regras de avaliação do resultado do batimento.

import 'package:flutter_test/flutter_test.dart';

import 'package:app_android/core/validation.dart';

void main() {
  group('parseMarkers', () {
    test('vazio retorna lista vazia', () {
      expect(parseMarkers(''), isEmpty);
      expect(parseMarkers('  '), isEmpty);
    });

    test('separa, remove espaços e ignora vazios', () {
      expect(parseMarkers(' a , b ,,c '), equals(['a', 'b', 'c']));
    });
  });

  group('avaliarResposta', () {
    test('status >= 400 é falha', () {
      final r = avaliarResposta(statusCode: 401, body: 'sucesso');
      expect(r.ok, isFalse);
      expect(r.message, contains('401'));
    });

    test('marcador de erro prevalece sobre sucesso', () {
      final r = avaliarResposta(
        statusCode: 200,
        body: 'sucesso mas erro',
        successMarkers: const ['sucesso'],
        errorMarkers: const ['erro'],
      );
      expect(r.ok, isFalse);
    });

    test('sem marcadores, 2xx é sucesso', () {
      final r = avaliarResposta(statusCode: 200, body: '');
      expect(r.ok, isTrue);
    });

    test('marcador de sucesso ausente é falha', () {
      final r = avaliarResposta(
        statusCode: 200,
        body: 'nada',
        successMarkers: const ['sucesso'],
      );
      expect(r.ok, isFalse);
    });
  });
}
