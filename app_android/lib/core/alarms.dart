// lib/core/alarms.dart
// Alarme exato do Android para o batimento automático com o app inativo.
// Um único alarme é agendado para o próximo horário devido e se reagenda
// sozinho após cada disparo.

import 'dart:ui';

import 'package:android_alarm_manager_plus/android_alarm_manager_plus.dart';

import 'models.dart';
import 'reminders.dart';
import 'scheduler.dart';
import 'store.dart';

/// Identificador fixo do alarme de batimento.
const int kPunchAlarmId = 7001;

/// Margem mínima quando o horário calculado já passou.
const Duration _kMinimumDelay = Duration(seconds: 2);

bool _ready = false;
String? _lastError;

String? get alarmLastError => _lastError;

/// Inicializa o plugin do AlarmManager (preguiçoso e protegido).
Future<bool> ensureAlarmsReady() async {
  if (_ready) return true;
  try {
    await AndroidAlarmManager.initialize();
    _ready = true;
    return true;
  } catch (error) {
    _lastError = '$error';
    return false;
  }
}

/// Calcula o próximo instante que precisa de verificação:
/// o menor entre a agenda recorrente e os agendamentos pontuais futuros.
DateTime? nextAlarmTime(
  ConfigData config,
  List<Schedule> pending, {
  DateTime? now,
}) {
  final reference = now ?? DateTime.now();

  DateTime? best = nextRun(
    config.parsedScheduleTimes,
    now: reference,
    holidays: config.parsedHolidays,
    days: config.parsedScheduleDays,
  );

  for (final schedule in pending) {
    if (schedule.status != 'pending') continue;
    if (!schedule.dateTime.isAfter(reference)) continue;
    if (best == null || schedule.dateTime.isBefore(best)) {
      best = schedule.dateTime;
    }
  }

  return best;
}

/// (Re)agenda o alarme para o próximo batimento devido.
/// Sem configuração válida ou sem horários, apenas cancela.
Future<void> reschedulePunchAlarm({DateTime? now}) async {
  if (!await ensureAlarmsReady()) return;

  try {
    await AndroidAlarmManager.cancel(kPunchAlarmId);
  } catch (_) {
    // alarme inexistente é normal
  }

  final config = await AppStore.instance.loadConfig();
  if (!config.isValidForExecution) return;

  final pending = await AppStore.instance.pendingSchedules();
  var when = nextAlarmTime(config, pending, now: now);
  if (when == null) return;

  final reference = now ?? DateTime.now();
  if (!when.isAfter(reference)) when = reference.add(_kMinimumDelay);

  final scheduled = await _scheduleAt(when, exact: true);
  if (!scheduled) {
    await _scheduleAt(when, exact: false);
  }
}

Future<bool> _scheduleAt(DateTime when, {required bool exact}) async {
  try {
    return await AndroidAlarmManager.oneShotAt(
      when,
      kPunchAlarmId,
      punchAlarmCallback,
      exact: exact,
      wakeup: true,
      rescheduleOnReboot: true,
    );
  } catch (error) {
    _lastError = '$error';
    return false;
  }
}

/// Cancela o alarme pendente.
Future<void> cancelPunchAlarm() async {
  if (!await ensureAlarmsReady()) return;
  try {
    await AndroidAlarmManager.cancel(kPunchAlarmId);
  } catch (error) {
    _lastError = '$error';
  }
}

/// Executado pelo Android no horário do alarme (app pode estar fechado).
@pragma('vm:entry-point')
Future<void> punchAlarmCallback() async {
  DartPluginRegistrant.ensureInitialized();

  final fired = await AppStore.instance.runDueCheck();

  // Reagenda o próximo horário antes de qualquer outra coisa.
  await reschedulePunchAlarm();

  if (fired == 0) return;

  final logs = await AppStore.instance.readLogs(limit: 1);
  final last = logs.isEmpty ? null : logs.first;
  await ReminderService.instance.showResult(
    last?.message ?? 'Verificação de ponto executada',
    success: last?.outcome == 'success',
  );
}
