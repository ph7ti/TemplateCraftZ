// test/core/scheduler_service_test.dart
// Testes da lógica pura usada pelo scheduler_service (sem WorkManager).

import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:app_android/core/models.dart';
import 'package:app_android/core/scheduler.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('checkAndGetDueRun', () {
    late SharedPreferences prefs;
    final times = [DailyTime(9, 0), DailyTime(13, 0)];
    final holidays = <DateTime>{};

    setUp(() async {
      SharedPreferences.setMockInitialValues({});
      prefs = await SharedPreferences.getInstance();
    });

    test('retorna disparo se dentro da tolerância e não disparou hoje', () {
      final now = DateTime(2026, 1, 5, 9, 0, 30);
      final due = checkAndGetDueRun(
        times: times,
        holidays: holidays,
        prefs: prefs,
        now: now,
        tolerance: const Duration(minutes: 1),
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
        tolerance: const Duration(minutes: 1),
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
        tolerance: const Duration(minutes: 1),
      );
      expect(due, isNull);
    });

    test('não dispara em fim de semana', () {
      // 2026-01-10 é sábado
      final now = DateTime(2026, 1, 10, 9, 0, 10);
      final due = checkAndGetDueRun(
        times: times,
        holidays: holidays,
        prefs: prefs,
        now: now,
        tolerance: const Duration(minutes: 30),
      );
      expect(due, isNull);
    });
  });
}
