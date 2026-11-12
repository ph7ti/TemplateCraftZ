// lib/core/scheduler.dart
// Port direto de core/scheduler.py — agenda recorrente diária (dias úteis + feriados).

import 'package:shared_preferences/shared_preferences.dart';

import 'models.dart';

/// Calcula o próximo horário de disparo em dia útil, pulando fins de semana e feriados.
/// Equivalente a `next_run` no Python.
///
/// [times] lista ordenada de DailyTime (hora, minuto).
/// [now] referência temporal (padrão: DateTime.now()).
/// [holidays] conjunto de datas (apenas date part) a pular.
/// Retorna o próximo DateTime de disparo, ou null se [times] vazio.
DateTime? nextRun(
  List<DailyTime> times, {
  DateTime? now,
  Set<DateTime> holidays = const {},
}) {
  if (times.isEmpty) return null;

  final reference = now ?? DateTime.now();
  final holidaySet = holidays;

  // Varre até 366 dias à frente (cobre ano bissexto + feriados extremos)
  for (var offset = 0; offset < 366; offset++) {
    final day = reference.add(Duration(days: offset));

    if (!_isBusinessDay(day, holidaySet)) continue;

    for (final t in times) {
      final candidate = DateTime(day.year, day.month, day.day, t.hour, t.minute);
      if (candidate.isAfter(reference)) {
        return candidate;
      }
    }
  }

  return null; // não encontrado no horizonte (improvável)
}

/// True se [day] é dia útil (segunda a sexta) e não está em [holidays].
/// Equivalente a `is_business_day` no Python.
bool _isBusinessDay(DateTime day, Set<DateTime> holidays) {
  // weekday: 1=Mon ... 7=Sun (Dart) vs 0=Mon ... 6=Sun (Python)
  // Em Dart: DateTime.monday=1 ... DateTime.friday=5, saturday=6, sunday=7
  final isWeekday = day.weekday >= 1 && day.weekday <= 5;
  final dateOnly = DateTime(day.year, day.month, day.day);
  final isHoliday = holidays.contains(dateOnly);
  return isWeekday && !isHoliday;
}

/// Parseia string '08:45,13:00,14:20,18:00' -> lista ordenada e deduplicada de DailyTime.
/// Equivalente a `parse_times` no Python.
List<DailyTime> parseTimes(String value) => DailyTime.parse(value);

/// Parseia string '2026-01-01,2026-12-25' -> conjunto de DateTime (date only).
/// Equivalente a `parse_holidays` no Python.
Set<DateTime> parseHolidays(String value) => Holiday.parse(value);

/// Chave usada no SharedPreferences para persistir último disparo da agenda recorrente.
const String _kLastRunKey = 'nexus_scheduler_last_run';

/// Carrega o timestamp do último disparo persistido (ou null).
/// Equivalente a `load_last_run` no Python.
DateTime? loadLastRun(SharedPreferences prefs) {
  final value = prefs.getString(_kLastRunKey);
  if (value == null) return null;
  try {
    return DateTime.parse(value);
  } on FormatException {
    return null;
  }
}

/// Persiste o timestamp do último disparo.
/// Equivalente a `save_last_run` no Python.
Future<void> saveLastRun(SharedPreferences prefs, DateTime dt) async {
  await prefs.setString(_kLastRunKey, dt.toIso8601String());
}

/// Verifica se já disparou hoje (evita re-disparo após reinício no mesmo dia).
/// Usa apenas a data (ignora hora) do último disparo salvo.
bool alreadyFiredToday(SharedPreferences prefs, {DateTime? now}) {
  final last = loadLastRun(prefs);
  if (last == null) return false;
  final reference = now ?? DateTime.now();
  return last.year == reference.year &&
      last.month == reference.month &&
      last.day == reference.day;
}

/// Calcula o próximo disparo e verifica se é "agora" (dentro de uma janela de tolerância).
/// Útil para o loop do worker.
///
/// [now] referência temporal (padrão: DateTime.now()).
/// Retorna o DateTime do disparo se estiver dentro de [tolerance] (para frente ou
/// para trás) e ainda não tiver disparado hoje, senão null.
DateTime? checkAndGetDueRun({
  required List<DailyTime> times,
  required Set<DateTime> holidays,
  required SharedPreferences prefs,
  DateTime? now,
  Duration tolerance = const Duration(minutes: 1),
}) {
  final reference = now ?? DateTime.now();

  // Considera cada horário do dia de referência, não apenas o "próximo",
  // para que o disparo seja detectado quando o instante atual já passou
  // do horário agendado por poucos segundos.
  for (final t in times) {
    final candidate = DateTime(
      reference.year,
      reference.month,
      reference.day,
      t.hour,
      t.minute,
    );
    final diff = reference.difference(candidate).abs();
    if (diff <= tolerance) {
      if (alreadyFiredToday(prefs, now: reference)) return null;
      return candidate;
    }
  }

  return null;
}
