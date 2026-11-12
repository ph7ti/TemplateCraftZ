// lib/core/scheduler_service.dart
// Serviço de agendamento em background (recorrente diária + one-shot).
// Usa workmanager para execução confiável em background no Android.

import 'dart:async';
import 'dart:convert';
import 'package:http/http.dart' as http;
import 'package:workmanager/workmanager.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'config.dart';
import 'post_core.dart';
import 'session.dart';
import 'logger.dart';
import 'agenda.dart';
import 'scheduler.dart';
import 'models.dart';

/// Nome da tarefa periódica do WorkManager.
const String _kPeriodicTaskName = 'nexus_periodic_check';

/// Intervalo mínimo do WorkManager (15 min).
const Duration _kPeriodicInterval = Duration(minutes: 15);

/// Inicializa o WorkManager e registra a tarefa periódica.
/// Deve ser chamado no `main()` antes de `runApp()`.
Future<void> initializeSchedulerService() async {
  await Workmanager().initialize(
    callbackDispatcher,
    isInDebugMode: false,
  );

  // Registra tarefa periódica (roda a cada 15 min mínimos)
  await Workmanager().registerPeriodicTask(
    _kPeriodicTaskName,
    _kPeriodicTaskName,
    frequency: _kPeriodicInterval,
    constraints: Constraints(
      networkType: NetworkType.connected,
      requiresBatteryNotLow: true,
    ),
    backoffPolicy: BackoffPolicy.exponential,
  );
}

/// Callback do WorkManager (roda em isolate separado).
/// Precisa ser função top-level ou static.
@pragma('vm:entry-point')
void callbackDispatcher() {
  Workmanager().executeTask((task, inputData) async {
    switch (task) {
      case _kPeriodicTaskName:
        await _runPeriodicCheck();
        return true;
      default:
        return false;
    }
  });
}

/// Executa verificação periódica: agenda recorrente + one-shot.
Future<void> _runPeriodicCheck() async {
  // 1. Carrega configuração
  final configService = ConfigService.instance;
  final config = await configService.load();

  if (!config.isValidForExecution) {
    // Não configurado — apenas registra log e sai
    await Logger.instance.log(LogEntry(
      timestampUtc: DateTime.now().toUtc().toIso8601String(),
      localTime: DateTime.now().toIso8601String(),
      status: 'skip',
      outcome: 'not_configured',
      message: 'Configuração incompleta, verificação pulada',
      attempts: '0',
      webhookOk: 'false',
    ));
    return;
  }

  // 2. Cria HTTP client com cookie jar compartilhado
  final cookieJar = CookieJar();
  final client = createBrowserClient(
    baseUrl: config.targetUrl,
    cookieJar: cookieJar,
  );

  // 3. Verifica agenda recorrente (dias úteis + feriados)
  final prefs = await SharedPreferences.getInstance();
  final times = config.parsedScheduleTimes;
  final holidays = config.parsedHolidays;

  final dueRecurring = checkAndGetDueRun(
    times: times,
    holidays: holidays,
    prefs: prefs,
    tolerance: const Duration(minutes: 2), // janela de 2 min
  );

  if (dueRecurring != null) {
    // Dispara batimento recorrente
    await _executeAndLog(
      config: config,
      client: client,
      cookieJar: cookieJar,
      operation: 'recurring',
      scheduledAt: dueRecurring,
    );
    // Marca como disparado hoje
    await saveLastRun(prefs, dueRecurring);
  }

  // 4. Verifica agendamentos one-shot (claimDue)
  final claimed = await claimDue(now: DateTime.now());
  for (final schedule in claimed) {
    await _executeAndLog(
      config: config,
      client: client,
      cookieJar: cookieJar,
      operation: 'one_shot',
      scheduledAt: schedule.dateTime,
      scheduleId: schedule.id,
    );
  }

  client.close();
}

/// Executa o fluxo de batimento e registra log + webhook.
Future<void> _executeAndLog({
  required ConfigData config,
  required http.Client client,
  required CookieJar cookieJar,
  required String operation,
  required DateTime scheduledAt,
  String? scheduleId,
}) async {
  final startTime = DateTime.now();

  // Executa POST
  final result = await executarPost(
    config: config,
    client: client,
    onProgress: (stage) {
      // Log de progresso opcional (pode ser enviado para UI via stream se app estiver aberto)
    },
  );

  final endTime = DateTime.now();
  final duration = endTime.difference(startTime).inMilliseconds;

  // Registra log local
  final logEntry = LogEntry(
    timestampUtc: startTime.toUtc().toIso8601String(),
    localTime: startTime.toIso8601String(),
    status: result.ok ? 'ok' : 'falha',
    outcome: result.ok ? 'success' : 'failure',
    message: result.body,
    attempts: '1', // http_retry não expõe contador
    webhookOk: 'false', // será atualizado se webhook enviado
  );
  await Logger.instance.log(logEntry);

  // Envia webhook se configurado
  if (config.webhookUrl.isNotEmpty) {
    final webhookOk = await _sendWebhook(
      url: config.webhookUrl,
      result: result,
      config: config,
      operation: operation,
      scheduleId: scheduleId,
    );
    // Atualiza última entrada de log com webhook status (simplificado: re-lê e re-escreve?)
    // Para MVP, apenas loga separadamente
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
}

/// Envia webhook (Adaptive Card) — port de send_webhook.py.
Future<bool> _sendWebhook({
  required String url,
  required ApiResult result,
  required ConfigData config,
  required String operation,
  String? scheduleId,
}) async {
  try {
    final client = http.Client();
    final maskedCpf = _maskCpf(config.cpf);
    final now = DateTime.now();
    final timeStr = '${now.day.toString().padLeft(2, '0')}/${now.month.toString().padLeft(2, '0')}/${now.year} '
        '${now.hour.toString().padLeft(2, '0')}:${now.minute.toString().padLeft(2, '0')}:${now.second.toString().padLeft(2, '0')}';

    final card = {
      'type': 'AdaptiveCard',
      '\$schema': 'http://adaptivecards.io/schemas/adaptive-card.json',
      'version': '1.5',
      'body': [
        {'type': 'TextBlock', 'text': 'Nexus | Ponto Digital', 'weight': 'Bolder', 'size': 'Medium'},
        {'type': 'TextBlock', 'text': timeStr, 'isSubtle': true, 'spacing': 'Small'},
        {'type': 'FactSet', 'facts': [
          {'title': 'Status', 'value': result.ok ? '✅ Sucesso' : '❌ Falha'},
          {'title': 'Operação', 'value': operation},
          if (scheduleId != null) {'title': 'Agendamento', 'value': scheduleId},
          {'title': 'CPF', 'value': maskedCpf},
          {'title': 'Mensagem', 'value': result.body.length > 200 ? '${result.body.substring(0, 200)}…' : result.body},
        ]},
      ],
    };

    final payload = {
      'attachments': [
        {'contentType': 'application/vnd.microsoft.card.adaptive', 'content': card},
      ],
    };

    final resp = await client.post(
      Uri.parse(url),
      headers: {'Content-Type': 'application/json; charset=utf-8'},
      body: jsonEncode(payload),
    ).timeout(const Duration(seconds: 30));

    client.close();
    return resp.statusCode >= 200 && resp.statusCode < 300;
  } catch (_) {
    return false;
  }
}

String _maskCpf(String cpf) {
  final digits = cpf.replaceAll(RegExp(r'\D'), '');
  if (digits.length <= 3) return '*' * digits.length;
  return '${digits.substring(0, 3)}${'*' * (digits.length - 3)}';
}
