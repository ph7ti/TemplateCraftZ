// lib/core/reminders.dart
// Lembretes inteligentes de batimento.
// Toda a inicialização é preguiçosa e protegida: se o plugin nativo falhar,
// o app continua funcionando e o erro fica disponível para diagnóstico.

import 'dart:ui';

import 'package:flutter/foundation.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:timezone/data/latest_all.dart' as tzdata;
import 'package:timezone/timezone.dart' as tz;

import 'models.dart';
import 'store.dart';

/// Canal usado pelas notificações de lembrete.
const String kReminderChannelId = 'nexus_reminders';
const String kReminderChannelName = 'Lembretes de ponto';

/// Faixas pré-definidas do "Bater em ...".
const List<int> kReminderPresets = [10, 15, 20, 30, 45, 60];

const int _baseId = 1000;
const int _snoozeId = 2000;

/// Ações possíveis na notificação.
class ReminderAction {
  static const String punchNow = 'punch_now';
  static const String snooze15 = 'snooze_15';
  static const String ignore = 'ignore';
}

class ReminderService {
  ReminderService._();
  static final ReminderService instance = ReminderService._();

  final FlutterLocalNotificationsPlugin _plugin =
      FlutterLocalNotificationsPlugin();

  bool _initialized = false;
  String? _lastError;

  /// Incrementado quando o usuário toca na notificação com o app aberto.
  final ValueNotifier<int> prompt = ValueNotifier<int>(0);

  String? get lastError => _lastError;
  bool get isInitialized => _initialized;

  /// Inicializa o plugin (idempotente e sem lançar exceção).
  Future<bool> ensureInitialized() async {
    if (_initialized) return true;
    try {
      tzdata.initializeTimeZones();
      try {
        tz.setLocalLocation(tz.getLocation('America/Sao_Paulo'));
      } catch (_) {
        // mantém o padrão do pacote
      }

      const settings = InitializationSettings(
        android: AndroidInitializationSettings('@mipmap/ic_launcher'),
      );

      await _plugin.initialize(
        settings,
        onDidReceiveNotificationResponse: _onForegroundResponse,
        onDidReceiveBackgroundNotificationResponse: notificationTapBackground,
      );
      _initialized = true;
      return true;
    } catch (error) {
      _lastError = '$error';
      return false;
    }
  }

  /// Pede permissões de notificação e de alarme exato (Android 12+).
  Future<bool> requestPermissions() async {
    if (!await ensureInitialized()) return false;
    try {
      final android = _plugin.resolvePlatformSpecificImplementation<
          AndroidFlutterLocalNotificationsPlugin>();
      final granted = await android?.requestNotificationsPermission();
      await android?.requestExactAlarmsPermission();
      return granted ?? true;
    } catch (error) {
      _lastError = '$error';
      return false;
    }
  }

  /// Agenda um lembrete semanal para cada combinação de dia e horário.
  ///
  /// [days] usa DateTime.weekday (1=seg ... 7=dom). O padrão é segunda a sexta.
  Future<int> scheduleDaily(
    List<DailyTime> times, {
    Set<int> days = const {1, 2, 3, 4, 5},
    bool requestExact = true,
  }) async {
    if (!await ensureInitialized()) return 0;
    if (times.isEmpty) return 0;

    if (requestExact) {
      try {
        await _plugin
            .resolvePlatformSpecificImplementation<
                AndroidFlutterLocalNotificationsPlugin>()
            ?.requestExactAlarmsPermission();
      } catch (_) {}
    }

    await _plugin.cancelAll();

    var scheduled = 0;
    final now = tz.TZDateTime.now(tz.local);
    final activeDays = days.isEmpty ? {1, 2, 3, 4, 5} : days;

    for (final day in activeDays) {
      for (var i = 0; i < times.length; i++) {
        final time = times[i];
        var when = tz.TZDateTime(
          tz.local,
          now.year,
          now.month,
          now.day,
          time.hour,
          time.minute,
        );
        // Avança até o próximo dia da semana escolhido.
        while (when.weekday != day) {
          when = when.add(const Duration(days: 1));
        }
        if (!when.isAfter(now)) {
          when = when.add(const Duration(days: 7));
        }

        final id = _baseId + day * 100 + i;
        final ok = await _scheduleOne(
          id: id,
          when: when,
          repeat: DateTimeComponents.dayOfWeekAndTime,
        );
        if (ok) scheduled++;
      }
    }

    return scheduled;
  }

  /// Tenta agendar com alarme exato e cai para o modo tolerante.
  Future<bool> _scheduleOne({
    required int id,
    required tz.TZDateTime when,
    DateTimeComponents? repeat,
  }) async {
    const title = 'Hora do ponto';
    const body = 'Toque para bater agora, adiar ou escolher outro horário.';

    try {
      await _plugin.zonedSchedule(
        id,
        title,
        body,
        when,
        _notificationDetails(),
        androidScheduleMode: AndroidScheduleMode.exactAllowWhileIdle,
        matchDateTimeComponents: repeat,
        payload: 'reminder',
      );
      return true;
    } catch (_) {
      try {
        await _plugin.zonedSchedule(
          id,
          title,
          body,
          when,
          _notificationDetails(),
          androidScheduleMode: AndroidScheduleMode.inexactAllowWhileIdle,
          matchDateTimeComponents: repeat,
          payload: 'reminder',
        );
        return true;
      } catch (error) {
        _lastError = '$error';
        return false;
      }
    }
  }

  /// Cancela todos os lembretes agendados.
  Future<void> cancelAll() async {
    if (!await ensureInitialized()) return;
    try {
      await _plugin.cancelAll();
    } catch (error) {
      _lastError = '$error';
    }
  }

  /// Reagenda um lembrete único daqui a [delay].
  Future<void> snooze(Duration delay) async {
    if (!await ensureInitialized()) return;
    final when = tz.TZDateTime.now(tz.local).add(delay);
    final id = _snoozeId + (DateTime.now().millisecondsSinceEpoch % 1000);
    await _scheduleOne(id: id, when: when);
  }

  /// Mostra uma notificação simples (usada para resultado do batimento).
  Future<void> showResult(String message, {bool success = true}) async {
    if (!await ensureInitialized()) return;
    try {
      await _plugin.show(
        _snoozeId + 500,
        success ? 'Ponto registrado' : 'Falha no ponto',
        message,
        const NotificationDetails(
          android: AndroidNotificationDetails(
            kReminderChannelId,
            kReminderChannelName,
            importance: Importance.high,
            priority: Priority.high,
          ),
        ),
      );
    } catch (error) {
      _lastError = '$error';
    }
  }

  NotificationDetails _notificationDetails() {
    return const NotificationDetails(
      android: AndroidNotificationDetails(
        kReminderChannelId,
        kReminderChannelName,
        channelDescription: 'Avisos para bater o ponto',
        importance: Importance.max,
        priority: Priority.high,
        category: AndroidNotificationCategory.reminder,
        actions: <AndroidNotificationAction>[
          AndroidNotificationAction(
            ReminderAction.punchNow,
            'Bater agora',
            showsUserInterface: false,
            cancelNotification: true,
          ),
          AndroidNotificationAction(
            ReminderAction.snooze15,
            'Adiar 15 min',
            showsUserInterface: false,
            cancelNotification: true,
          ),
          AndroidNotificationAction(
            ReminderAction.ignore,
            'Ignorar',
            showsUserInterface: false,
            cancelNotification: true,
          ),
        ],
      ),
    );
  }

  void _onForegroundResponse(NotificationResponse response) {
    // Toque no corpo ou ação: abre o diálogo no app.
    if (response.actionId == null || response.actionId!.isEmpty) {
      prompt.value = prompt.value + 1;
    }
  }

  /// True quando o app foi aberto por um toque na notificação.
  Future<bool> launchedFromNotification() async {
    if (!await ensureInitialized()) return false;
    try {
      final details = await _plugin.getNotificationAppLaunchDetails();
      return details?.didNotificationLaunchApp ?? false;
    } catch (error) {
      _lastError = '$error';
      return false;
    }
  }
}

/// Executa ações em segundo plano (app fechado).
@pragma('vm:entry-point')
void notificationTapBackground(NotificationResponse response) async {
  DartPluginRegistrant.ensureInitialized();
  final service = ReminderService.instance;
  await service.ensureInitialized();

  switch (response.actionId) {
    case ReminderAction.punchNow:
      final message = await AppStore.instance.submit();
      await service.showResult(
        message,
        success: message.toLowerCase().contains('sucesso'),
      );
      break;
    case ReminderAction.snooze15:
      await service.snooze(const Duration(minutes: 15));
      break;
    default:
      break;
  }
}
