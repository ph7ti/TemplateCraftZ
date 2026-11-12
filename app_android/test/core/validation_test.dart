// test/core/validation_test.dart
// Testes unitários para validation.dart — espelham test_validation.py

import 'package:flutter_test/flutter_test.dart';
import 'package:app_android/core/validation.dart';

void main() {
  group('parseMarkers', () {
    test('null ou vazio retorna lista vazia', () {
      expect(parseMarkers(null), isEmpty);
      expect(parseMarkers(''), isEmpty);
      expect(parseMarkers('   '), isEmpty);
    });

    test('split por vírgula, trim, remove vazios', () {
      expect(parseMarkers('a,b,c'), equals(['a', 'b', 'c']));
      expect(parseMarkers(' a , b , c '), equals(['a', 'b', 'c']));
      expect(parseMarkers('a,,b'), equals(['a', 'b']));
      expect(parseMarkers(',a,b,'), equals(['a', 'b']));
    });

    test('preserva substrings com espaços internos', () {
      expect(parseMarkers('foo bar, baz'), equals(['foo bar', 'baz']));
    });
  });

  group('avaliarResposta', () {
    const successMarkers = ['sucesso', 'ok'];
    const errorMarkers = ['erro', 'falha'];

    test('status >= 400 => falha imediata, ignora marcadores', () {
      final r = avaliarResposta(
        statusCode: 401,
        body: 'sucesso',
        successMarkers: successMarkers,
        errorMarkers: errorMarkers,
      );
      expect(r.ok, isFalse);
      expect(r.message, contains('401'));
    });

    test('status 500 => falha', () {
      final r = avaliarResposta(statusCode: 500, body: '');
      expect(r.ok, isFalse);
      expect(r.message, contains('500'));
    });

    test('errorMarker no body => falha (prevalece sobre successMarker)', () {
      final r = avaliarResposta(
        statusCode: 200,
        body: 'sucesso mas erro aqui',
        successMarkers: successMarkers,
        errorMarkers: errorMarkers,
      );
      expect(r.ok, isFalse);
      expect(r.message, contains('erro'));
    });

    test('successMarker encontrado => sucesso', () {
      final r = avaliarResposta(
        statusCode: 200,
        body: 'processado com sucesso',
        successMarkers: successMarkers,
        errorMarkers: errorMarkers,
      );
      expect(r.ok, isTrue);
      expect(r.message, contains('sucesso'));
    });

    test('successMarkers configurado mas nenhum no body => falha', () {
      final r = avaliarResposta(
        statusCode: 200,
        body: 'nada aqui',
        successMarkers: successMarkers,
        errorMarkers: errorMarkers,
      );
      expect(r.ok, isFalse);
      expect(r.message, contains('não encontrado'));
    });

    test('sem marcadores, status 2xx => sucesso', () {
      final r = avaliarResposta(statusCode: 200, body: '');
      expect(r.ok, isTrue);
      expect(r.message, 'Status 200');
    });

    test('sem marcadores, status 3xx => sucesso', () {
      final r = avaliarResposta(statusCode: 302, body: '');
      expect(r.ok, isTrue);
      expect(r.message, 'Status 302');
    });

    test('sem marcadores, status 4xx => falha', () {
      final r = avaliarResposta(statusCode: 404, body: '');
      expect(r.ok, isFalse);
      expect(r.message, contains('404'));
    });

    test('status null sem marcadores => falha', () {
      final r = avaliarResposta(statusCode: null, body: '');
      expect(r.ok, isFalse);
      expect(r.message, contains('desconhecido'));
    });

    test('body null tratado como vazio', () {
      final r = avaliarResposta(statusCode: 200, body: '');
      expect(r.ok, isTrue);
    });

    test('case-sensitive: marcador maiúsculo não matcha minúsculo', () {
      final r = avaliarResposta(
        statusCode: 200,
        body: 'SUCESSO',
        successMarkers: ['sucesso'],
      );
      expect(r.ok, isFalse);
    });
  });
}
