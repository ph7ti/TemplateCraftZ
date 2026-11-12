// lib/core/scheduler.dart
// Agenda recorrente diária (dias úteis + feriados). Funções puras, sem plugins.

import 'models.dart';

/// True se [day] é dia útil (segunda a sexta) e não está em [holidays].
bool isBusinessDay(DateTime day, Set<DateTime> holidays) {
  final isWeekday =
      day.weekday >= DateTime.monday && day.weekday <= DateTime.friday;
  final dateOnly = DateTime(day.year, day.month, day.day);
  return isWeekday && !holidays.contains(dateOnly);
}

/// Próximo horário de disparo em dia útil, ou null se [times] estiver vazio.
DateTime? nextRun(
  List<DailyTime> times, {
  DateTime? now,
  Set<DateTime> holidays = const {},
}) {
  if (times.isEmpty) return null;

  final reference = now ?? DateTime.now();

  for (var offset = 0; offset < 366; offset++) {
    final day = reference.add(Duration(days: offset));
    if (!isBusinessDay(day, holidays)) continue;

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
