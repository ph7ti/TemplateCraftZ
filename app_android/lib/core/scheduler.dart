// lib/core/scheduler.dart
// Agenda recorrente: dias escolhidos + feriados. Funções puras, sem plugins.

import 'models.dart';

/// True se [day] está entre os [days] escolhidos e não é feriado.
bool isSelectedDay(
  DateTime day,
  Set<int> days,
  Set<DateTime> holidays,
) {
  final dateOnly = DateTime(day.year, day.month, day.day);
  final active = days.isEmpty ? const {1, 2, 3, 4, 5} : days;
  return active.contains(day.weekday) && !holidays.contains(dateOnly);
}

/// Compatibilidade: dia útil clássico (segunda a sexta), sem feriados.
bool isBusinessDay(DateTime day, Set<DateTime> holidays) =>
    isSelectedDay(day, const {1, 2, 3, 4, 5}, holidays);

/// Próximo horário de disparo, ou null se [times] estiver vazio.
DateTime? nextRun(
  List<DailyTime> times, {
  DateTime? now,
  Set<DateTime> holidays = const {},
  Set<int> days = const {1, 2, 3, 4, 5},
}) {
  if (times.isEmpty) return null;

  final reference = now ?? DateTime.now();

  for (var offset = 0; offset < 366; offset++) {
    final day = reference.add(Duration(days: offset));
    if (!isSelectedDay(day, days, holidays)) continue;

    for (final t in times) {
      final candidate =
          DateTime(day.year, day.month, day.day, t.hour, t.minute);
      if (candidate.isAfter(reference)) return candidate;
    }
  }

  return null;
}

/// Parseia '08:45,13:00' em lista ordenada de [DailyTime].
List<DailyTime> parseTimes(String value) => DailyTime.parse(value);

/// Parseia '2026-01-01,2026-12-25' em conjunto de datas.
Set<DateTime> parseHolidays(String value) => Holiday.parse(value);
