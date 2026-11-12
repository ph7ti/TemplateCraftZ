// test/core/scheduler_service_test.dart
// Testes para scheduler_service.dart (lógica pura, sem WorkManager)

import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:app_android/core/scheduler_service.dart';
import 'package:app_android/core/models.dart';
import 'package:app_android/core/scheduler.dart';

void main() {
  setUp(() {
    SharedPreferences.setMockInitialValues({});
  });

  group('_maskCpf', () {
    test('mascara CPF corretamente', () {
      expect(_maskCpf('12345678901'), '123*******');
      expect(_maskCpf('12'), '**');
      expect(_maskCpf(''), '');
      expect(_maskCpf('123.456.789-01'), '123*******');
    });
  });

  group('checkAndGetDueRun integration', () {
    late Map<String, Object?> prefs;
    final times = [DailyTime(9, 0), DailyTime(13, 0)];
    final holidays = <DateTime>{};

    setUp(() {
      prefs = <String, Object?>{};
    });

    test('retorna disparo se dentro da tolerância e não disparou hoje', () {
      final now = DateTime(2026, 1, 5, 9, 0, 30);
      final due = checkAndGetDueRun(
        times: times,
        holidays: holidays,
        prefs: prefs,
        now: now,
        tolerance: Duration(minutes: 1),
      );
      expect(due, equals(DateTime(2026, 1, 5, 9, 0)));
    });

    test('retorna null se fora da tolerância', () {
      final now = DateTime(2026, 1, 5, 9, 2);
      final due = checkAndGetDueRun(
        times: times,
        holidays: holidays,
        prefs: prefs,
        now: now,
        tolerance: Duration(minutes: 1),
      );
      expect(due, isNull);
    });

    test('retorna null se já disparou hoje', () async {
      final now = DateTime(2026, 1, 5, 9, 0, 30);
      await saveLastRun(prefs, DateTime(2026, 1, 5, 9, 0));
      final due = checkAndGetDueRun(
        times: times,
        holidays: holidays,
        prefs: prefs,
        now: now,
        tolerance: Duration(minutes: 1),
      );
      expect(due, isNull);
    });

    test('pula fim de semana', () {
      // 2026-01-10 é sábado
      final now = DateTime(2026, 1, 10, 8, 0);
      final due = checkAndGetDueRun(
        times: times,
        holidays: holidays,
        prefs: prefs,
        now: now,
        tolerance: Duration(minutes: 30),
      );
      // Deve pular para segunda 2026-01-12
      expect(due, isNull); // fora da tolerância de 30 min
    });
  });
}

String _maskCpf(String cpf) {
  final digits = cpf.replaceAll(RegExp(r'\D'), '');
  if (digits.length <= 3) return '*' * digits.length;
  return '${digits.substring(0, 3)}${'*' * (digits.length - 3)}';
}
