// test/core/scheduler_test.dart
// Testes unitários para scheduler.dart — espelham test_scheduler.py

import 'package:flutter_test/flutter_test.dart';
import 'package:app_android/core/scheduler.dart';
import 'package:app_android/core/models.dart';

void main() {
  group('parseTimes', () {
    test('string vazia retorna lista vazia', () {
      expect(parseTimes(''), isEmpty);
      expect(parseTimes('   '), isEmpty);
    });

    test('parseia horários válidos, ordena e deduplica', () {
      final r = parseTimes('13:00,08:45,18:00,14:20');
      expect(r, equals([
        DailyTime(8, 45),
        DailyTime(13, 0),
        DailyTime(14, 20),
        DailyTime(18, 0),
      ]));
    });

    test('ignora partes inválidas', () {
      final r = parseTimes('08:45,invalido,13:00,25:00,14:20');
      expect(r, equals([
        DailyTime(8, 45),
        DailyTime(13, 0),
        DailyTime(14, 20),
      ]));
    });

    test('remove duplicatas', () {
      final r = parseTimes('08:45,08:45,13:00');
      expect(r, equals([DailyTime(8, 45), DailyTime(13, 0)]));
    });
  });

  group('parseHolidays', () {
    test('string vazia retorna conjunto vazio', () {
      expect(parseHolidays(''), isEmpty);
    });

    test('parseia datas ISO válidas', () {
      final r = parseHolidays('2026-01-01,2026-12-25');
      expect(r, equals({
        DateTime(2026, 1, 1),
        DateTime(2026, 12, 25),
      }));
    });

    test('ignora partes inválidas', () {
      final r = parseHolidays('2026-01-01,invalido,2026-12-25');
      expect(r, equals({DateTime(2026, 1, 1), DateTime(2026, 12, 25)}));
    });
  });

  group('nextRun', () {
    final times = [DailyTime(9, 0), DailyTime(13, 0), DailyTime(17, 30)];
    final holidays = <DateTime>{DateTime(2026, 1, 1)}; // quinta-feira

    test('retorna null se times vazio', () {
      expect(nextRun([], now: DateTime(2026, 1, 5)), isNull);
    });

    test('mesmo dia, próximo horário futuro', () {
      // 2026-01-05 é segunda-feira
      final now = DateTime(2026, 1, 5, 8, 0); // antes das 9h
      final next = nextRun(times, now: now);
      expect(next, equals(DateTime(2026, 1, 5, 9, 0)));
    });

    test('mesmo dia, pula horários passados', () {
      final now = DateTime(2026, 1, 5, 10, 0); // depois das 9h, antes das 13h
      final next = nextRun(times, now: now);
      expect(next, equals(DateTime(2026, 1, 5, 13, 0)));
    });

    test('pula para o próximo dia útil se todos horários passaram', () {
      final now = DateTime(2026, 1, 5, 18, 0); // depois das 17:30
      final next = nextRun(times, now: now);
      // 2026-01-06 é terça-feira
      expect(next, equals(DateTime(2026, 1, 6, 9, 0)));
    });

    test('pula fim de semana', () {
      // 2026-01-09 é sexta-feira, 18:00 -> próximo dia útil é 2026-01-12 (segunda)
      final now = DateTime(2026, 1, 9, 18, 0);
      final next = nextRun(times, now: now);
      expect(next, equals(DateTime(2026, 1, 12, 9, 0)));
    });

    test('pula feriado', () {
      // 2026-01-01 é feriado (quinta), next run deve pular para 2026-01-02 (sexta)
      final now = DateTime(2025, 12, 31, 18, 0);
      final next = nextRun(times, now: now, holidays: holidays);
      expect(next, equals(DateTime(2026, 1, 2, 9, 0)));
    });

    test('feriado no fim de semana não afeta (já é fim de semana)', () {
      // 2026-01-03 é sábado, 2026-01-04 domingo
      final holidaysWeekend = {DateTime(2026, 1, 3)};
      final now = DateTime(2026, 1, 2, 18, 0); // sexta
      final next = nextRun(times, now: now, holidays: holidaysWeekend);
      // Deve ir para segunda 2026-01-05
      expect(next, equals(DateTime(2026, 1, 5, 9, 0)));
    });
  });

  group('loadLastRun / saveLastRun / alreadyFiredToday', () {
    late Map<String, Object?> prefs;

    setUp(() {
      prefs = <String, Object?>{};
    });

    test('loadLastRun retorna null se não salvo', () {
      expect(loadLastRun(prefs), isNull);
    });

    test('saveLastRun persiste e loadLastRun recupera', () async {
      final dt = DateTime(2026, 1, 15, 9, 0);
      await saveLastRun(prefs, dt);
      expect(loadLastRun(prefs), equals(dt));
    });

    test('alreadyFiredToday false se não salvo', () {
      expect(alreadyFiredToday(prefs), isFalse);
    });

    test('alreadyFiredToday true se mesmo dia', () async {
      final dt = DateTime(2026, 1, 15, 9, 0);
      await saveLastRun(prefs, dt);
      expect(alreadyFiredToday(prefs, now: DateTime(2026, 1, 15, 23, 59)), isTrue);
    });

    test('alreadyFiredToday false se dia diferente', () async {
      final dt = DateTime(2026, 1, 15, 9, 0);
      await saveLastRun(prefs, dt);
      expect(alreadyFiredToday(prefs, now: DateTime(2026, 1, 16, 0, 0)), isFalse);
    });
  });

  group('checkAndGetDueRun', () {
    late Map<String, Object?> prefs;
    final times = [DailyTime(9, 0), DailyTime(13, 0)];
    final holidays = <DateTime>{};

    setUp(() {
      prefs = <String, Object?>{};
    });

    test('retorna disparo se dentro da tolerância e não disparou hoje', () {
      final now = DateTime(2026, 1, 5, 9, 0, 30); // 30s depois das 9h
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
      final now = DateTime(2026, 1, 5, 9, 2); // 2min depois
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
  });
}
