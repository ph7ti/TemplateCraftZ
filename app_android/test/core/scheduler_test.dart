// test/core/scheduler_test.dart
// Testes das regras de agenda (funções puras).

import 'package:flutter_test/flutter_test.dart';

import 'package:app_android/core/models.dart';
import 'package:app_android/core/scheduler.dart';

void main() {
  group('parseTimes', () {
    test('string vazia retorna lista vazia', () {
      expect(parseTimes(''), isEmpty);
    });

    test('ordena e remove duplicatas', () {
      final r = parseTimes('13:00,08:45,08:45');
      expect(r, equals([const DailyTime(8, 45), const DailyTime(13, 0)]));
    });

    test('ignora entradas inválidas', () {
      final r = parseTimes('08:45,xx,25:00');
      expect(r, equals([const DailyTime(8, 45)]));
    });
  });

  group('parseHolidays', () {
    test('converte datas ISO', () {
      final r = parseHolidays('2026-01-01,2026-12-25');
      expect(r, contains(DateTime(2026, 1, 1)));
      expect(r, contains(DateTime(2026, 12, 25)));
    });
  });

  group('isBusinessDay', () {
    test('segunda a sexta são úteis', () {
      expect(isBusinessDay(DateTime(2026, 1, 5), {}), isTrue); // segunda
      expect(isBusinessDay(DateTime(2026, 1, 9), {}), isTrue); // sexta
    });

    test('fim de semana não é útil', () {
      expect(isBusinessDay(DateTime(2026, 1, 10), {}), isFalse); // sábado
      expect(isBusinessDay(DateTime(2026, 1, 11), {}), isFalse); // domingo
    });

    test('feriado não é útil', () {
      final holidays = {DateTime(2026, 1, 1)};
      expect(isBusinessDay(DateTime(2026, 1, 1), holidays), isFalse);
    });
  });

  group('isSelectedDay', () {
    test('respeita os dias escolhidos', () {
      final days = {DateTime.saturday, DateTime.sunday};
      expect(isSelectedDay(DateTime(2026, 1, 10), days, {}), isTrue); // sábado
      expect(isSelectedDay(DateTime(2026, 1, 5), days, {}), isFalse); // segunda
    });

    test('conjunto vazio cai no padrão seg-sex', () {
      expect(isSelectedDay(DateTime(2026, 1, 5), {}, {}), isTrue);
      expect(isSelectedDay(DateTime(2026, 1, 10), {}, {}), isFalse);
    });
  });

  group('nextRun', () {
    final times = [const DailyTime(9, 0), const DailyTime(13, 0)];

    test('retorna null sem horários', () {
      expect(nextRun([], now: DateTime(2026, 1, 5)), isNull);
    });

    test('mesmo dia, próximo horário', () {
      final next = nextRun(times, now: DateTime(2026, 1, 5, 8, 0));
      expect(next, equals(DateTime(2026, 1, 5, 9, 0)));
    });

    test('pula horários já passados', () {
      final next = nextRun(times, now: DateTime(2026, 1, 5, 10, 0));
      expect(next, equals(DateTime(2026, 1, 5, 13, 0)));
    });

    test('próximo dia útil após o último horário', () {
      final next = nextRun(times, now: DateTime(2026, 1, 5, 18, 0));
      expect(next, equals(DateTime(2026, 1, 6, 9, 0)));
    });

    test('sexta à noite vai para segunda', () {
      final next = nextRun(times, now: DateTime(2026, 1, 9, 18, 0));
      expect(next, equals(DateTime(2026, 1, 12, 9, 0)));
    });

    test('pula feriado', () {
      final next = nextRun(
        times,
        now: DateTime(2025, 12, 31, 18, 0),
        holidays: {DateTime(2026, 1, 1)},
      );
      expect(next, equals(DateTime(2026, 1, 2, 9, 0)));
    });

    test('respeita dias personalizados (sábado)', () {
      // sexta 18h, com apenas sábado ativo
      final next = nextRun(
        times,
        now: DateTime(2026, 1, 9, 18, 0),
        days: {DateTime.saturday},
      );
      expect(next, equals(DateTime(2026, 1, 10, 9, 0)));
    });
  });
}
