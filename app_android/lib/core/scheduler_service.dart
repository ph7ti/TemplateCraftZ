// lib/core/scheduler_service.dart
// Serviço de agendamento em background (recorrente diária + one-shot).
// Usa flutter_background_service (foreground service Android) em vez de workmanager,
// que aplica a v1 embedding removida no Flutter atual.

import 'dart:async';
import 'dart:convert';
import 'dart:ui';

import 'package:flutter_background_service/flutter_background_service.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

import 'agenda.dart';
import 'config.dart';
import 'logger.dart';
import 'models.dart';
import 'post_core.dart';
import 'scheduler.dart';
import 'session.dart';

/// Intervalo entre verificações no serviço de background.
const Duration kCheckInterval = Duration(minutes: 1);

/// ID do canal de notificação do serviço.
const String kNotificationChannelId = 'nexus_background';

/// ID da notificação persistente.
const int kNotificationId = 888;

/// Inicializa e (opcionalmente) inicia o serviço de background.
/// Deve ser chamado no `main()` antes de `runApp()`.
Future<void> initializeSchedulerService({bool autoStart = true}) async {
  final service = FlutterBackgroundService();

  await service.configure(
    androidConfiguration: AndroidConfiguration(
      onStart: nexusServiceOnStart,
      autoStart: autoStart,
      isForegroundMode: true,
      notificationChannelId: kNotificationChannelId,
      initialNotificationTitle: 'Nexus Ponto',
      initialNotificationContent: 'Monitorando agendamentos',
      foregroundServiceNotificationId: kNotificationId,
    ),
    iosConfiguration: IosConfiguration(
      autoStart: false,
      onForeground: nexusServiceOnStart,
      onBackground: nexusServiceOnBackground,
    ),
  );

  if (autoStart) {
    await service.startService();
  }
}

/// Callback iOS para modo background.
@pragma('vm:entry-point')
Future<bool> nexusServiceOnBackground(ServiceInstance service) async {
  DartPluginRegistrant.ensureInitialized();
  return true;
}

/// Callback executado dentro do isolate do serviço.
@pragma('vm:entry-point')
void nexusServiceOnStart(ServiceInstance service) async {
  DartPluginRegistrant.ensureInitialized();

  if (service is AndroidServiceInstance) {
    service.on('stop').listen((_) async {
      await service.stopSelf();
    });
  }

  // Primeira verificação imediata e depois a cada [kCheckInterval].
  await runDueCheck();
  Timer.periodic(kCheckInterval, (_) => runDueCheck());
}

/// Verifica agendamentos devidos e executa o batimento. Retorna quantos disparos ocorreram.
Future<int> runDueCheck({DateTime? now}) async {
  final reference = now ?? DateTime.now();
  final config = await ConfigService.instance.load();

  if (!config.isValidForExecution) {
    return 0;
  }

  var fired = 0;
  final prefs = await SharedPreferences.getInstance();

  // 1. Agenda recorrente diária
  final hours = config.parsedScheduleTimes;
  final due = checkAndGetDueRun(
    times: hours,
    holidays: config.parsedHolidays,
    prefs: prefs,
    now: reference,
    tolerance: const Duration(minutes: 2),
  );

  if (due != null) {
    await _executeAndLog(
      config: config,
      operation: 'recurring',
      scheduledAt: due,
    );
    await saveLastRun(prefs, due);
    fired++;
  }

  // 2. Agendamentos one-shot
  final claimed = await claimDue(now: reference);
  for (final schedule in claimed) {
    await _executeAndLog(
      config: config,
      operation: 'one_shot',
      scheduledAt: schedule.dateTime,
      scheduleId: schedule.id,
    );
    fired++;
  }

  return fired;
}

/// Executa o batimento e grava log (+ webhook, se configurado).
Future<void> _executeAndLog({
  required ConfigData config,
  required String operation,
  required DateTime scheduledAt,
  String? scheduleId,
}) async {
  final startedAt = DateTime.now();
  final cookieJar = CookieJar();
  final client = createBrowserClient(baseUrl: config.targetUrl, cookieJar: cookieJar);

  ApiResult result;
  try {
    result = await executarPost(config: config, client: client);
  } finally {
    client.close();
  }

  final elapsed = DateTime.now().difference(startedAt).inMilliseconds;

  await Logger.instance.log(LogEntry(
    timestampUtc: startedAt.toUtc().toIso8601String(),
    localTime: startedAt.toIso8601String(),
    status: result.ok ? 'ok' : 'falha',
    outcome: result.ok ? 'success' : 'failure',
    message: '[$operation] ${result.body} (${elapsed}ms)',
    attempts: '1',
    webhookOk: 'false',
  ));

  if (config.webhookUrl.isEmpty) return;

  final webhookOk = await sendWebhook(
    url: config.webhookUrl,
    result: result,
    config: config,
    operation: operation,
    scheduleId: scheduleId,
  );

  await Logger.instance.log(LogEntry(
    timestampUtc: DateTime.now().toUtc().toIso8601String(),
    localTime: DateTime.now().toIso8601String(),
    status: 'webhook',
    outcome: webhookOk ? 'success' : 'failure',
    message: webhookOk ? 'Webhook entregue' : 'Falha no webhook',
    attempts: '1',
    webhookOk: webhookOk.toString(),
  ));
}

/// Envia Adaptive Card para o Power Automate/Teams.
Future<bool> sendWebhook({
  required String url,
  required ApiResult result,
  required ConfigData config,
  required String operation,
  String? scheduleId,
}) async {
  final now = DateTime.now();
  final timeStr = '${_two(now.day)}/${_two(now.month)}/${now.year} '
      '${_two(now.hour)}:${_two(now.minute)}:${_two(now.second)}';

  final card = {
    'type': 'AdaptiveCard',
    r'$schema': 'http://adaptivecards.io/schemas/adaptive-card.json',
    'version': '1.5',
    'body': [
      {
        'type': 'TextBlock',
        'text': 'Nexus | Ponto Digital',
        'weight': 'Bolder',
        'size': 'Medium',
      },
      {'type': 'TextBlock', 'text': timeStr, 'isSubtle': true, 'spacing': 'Small'},
      {
        'type': 'FactSet',
        'facts': [
          {'title': 'Status', 'value': result.ok ? 'Sucesso' : 'Falha'},
          {'title': 'Operação', 'value': operation},
          if (scheduleId != null) {'title': 'Agendamento', 'value': scheduleId},
          {'title': 'CPF', 'value': maskCpf(config.cpf)},
          {'title': 'Mensagem', 'value': _truncate(result.body, 200)},
        ],
      },
    ],
  };

  final payload = {
    'attachments': [
      {
        'contentType': 'application/vnd.microsoft.card.adaptive',
        'content': card,
      },
    ],
  };

  final client = http.Client();
  try {
    final resp = await client
        .post(
          Uri.parse(url),
          headers: const {'Content-Type': 'application/json; charset=utf-8'},
          body: jsonEncode(payload),
        )
        .timeout(const Duration(seconds: 30));
    return resp.statusCode >= 200 && resp.statusCode < 300;
  } catch (_) {
    return false;
  } finally {
    client.close();
  }
}

/// Mascara o CPF mantendo os três primeiros dígitos.
String maskCpf(String cpf) {
  final digits = cpf.replaceAll(RegExp(r'\D'), '');
  if (digits.length <= 3) return '*' * digits.length;
  return '${digits.substring(0, 3)}${'*' * (digits.length - 3)}';
}

String _two(int v) => v.toString().padLeft(2, '0');

String _truncate(String s, int max) => s.length > max ? '${s.substring(0, max)}…' : s;
