// lib/core/models.dart
// Modelos de dados puros (sem dependências de UI ou platform).
// Correspondem às estruturas usadas no core Python (post_core, logger, scheduler, agenda).

const String kDefaultTargetUrl = 'https://agility.nexusweb.com.br';

const String kDefaultWeekdays = '1,2,3,4,5';

/// Converte '1,3,5' em conjunto de dias; vazio cai no padrao seg-sex.
Set<int> parseWeekdays(String value) {
  final days = <int>{};
  for (final part in value.split(',')) {
    final day = int.tryParse(part.trim());
    if (day != null && day >= 1 && day <= 7) days.add(day);
  }
  if (days.isEmpty) return {1, 2, 3, 4, 5};
  return days;
}

/// Rotulo curto do dia da semana.
String weekdayLabel(int day) {
  const labels = ['', 'Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sab', 'Dom'];
  return day >= 1 && day <= 7 ? labels[day] : '?';
}

/// Resultado de uma chamada a API de ponto.
class ApiResult {
  const ApiResult({required this.ok, required this.body, this.statusCode});

  final bool ok;
  final String body;
  final int? statusCode;

  factory ApiResult.success({required String body, int? statusCode}) {
    return ApiResult(ok: true, body: body, statusCode: statusCode);
  }

  factory ApiResult.failure({required String body, int? statusCode}) {
    return ApiResult(ok: false, body: body, statusCode: statusCode);
  }
}

/// Entrada de log (schema fixo compatível com CSV Python: log_YYYY_MM.csv).
class LogEntry {
  const LogEntry({
    required this.timestampUtc,
    required this.localTime,
    required this.status,
    required this.outcome,
    required this.message,
    required this.attempts,
    required this.webhookOk,
  });

  final String timestampUtc; // ISO 8601 UTC
  final String localTime; // ISO 8601 local
  final String status; // 'ok' | 'falha' | ...
  final String outcome; // 'success' | 'failure' | ...
  final String message; // mensagem descritiva
  final String attempts; // número de tentativas
  final String webhookOk; // 'true' | 'false' | ''

  /// Cria a partir de um mapa (linha CSV lida).
  factory LogEntry.fromMap(Map<String, String> map) {
    return LogEntry(
      timestampUtc: map['timestamp_utc'] ?? '',
      localTime: map['local_time'] ?? '',
      status: map['status'] ?? '',
      outcome: map['outcome'] ?? '',
      message: map['message'] ?? '',
      attempts: map['attempts'] ?? '',
      webhookOk: map['webhook_ok'] ?? '',
    );
  }

  /// Converte para mapa (escrita CSV).
  Map<String, String> toMap() {
    return {
      'timestamp_utc': timestampUtc,
      'local_time': localTime,
      'status': status,
      'outcome': outcome,
      'message': message,
      'attempts': attempts,
      'webhook_ok': webhookOk,
    };
  }

  /// Cabeçalho CSV fixo (ordem importa).
  static const List<String> csvHeaders = [
    'timestamp_utc',
    'local_time',
    'status',
    'outcome',
    'message',
    'attempts',
    'webhook_ok',
  ];
}

/// Agendamento one-shot (dia + hora) — equivalente a `core/agenda.py`.
class Schedule {
  const Schedule({
    required this.id,
    required this.dateTime,
    required this.createdAt,
    this.status = 'pending',
    this.firedAt,
  });

  final String id; // UUID hex
  final DateTime dateTime; // quando disparar
  final DateTime createdAt; // quando criado
  final String status; // 'pending' | 'fired' | 'error'
  final DateTime? firedAt; // quando foi disparado

  factory Schedule.fromJson(Map<String, dynamic> json) {
    return Schedule(
      id: json['id'] as String,
      dateTime: DateTime.parse(json['datetime'] as String),
      createdAt: DateTime.parse(json['created_at'] as String),
      status: json['status'] as String? ?? 'pending',
      firedAt: json['fired_at'] != null
          ? DateTime.parse(json['fired_at'] as String)
          : null,
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'datetime': dateTime.toIso8601String(),
      'created_at': createdAt.toIso8601String(),
      'status': status,
      if (firedAt != null) 'fired_at': firedAt!.toIso8601String(),
    };
  }

  Schedule copyWith({
    String? id,
    DateTime? dateTime,
    DateTime? createdAt,
    String? status,
    DateTime? firedAt,
  }) {
    return Schedule(
      id: id ?? this.id,
      dateTime: dateTime ?? this.dateTime,
      createdAt: createdAt ?? this.createdAt,
      status: status ?? this.status,
      firedAt: firedAt ?? this.firedAt,
    );
  }
}

/// Configuração da aplicação (sem cofre/token — apenas prefs simples).
class ConfigData {
  const ConfigData({
    this.cpf = '',
    this.senha = '',
    this.targetUrl = kDefaultTargetUrl,
    this.webhookUrl = '',
    this.successMarkers = const [],
    this.errorMarkers = const [],
    this.captchaPath = '/captcha.asp',
    this.loginPath = '/default.asp',
    this.localCode = '5469',
    this.fieldCode = '2',
    this.actionCode = '1',
    this.schedule = '',
    this.holidays = '',
    this.scheduleDays = kDefaultWeekdays,
    this.reminderDays = kDefaultWeekdays,
    this.reminders = '',
    this.remindersEnabled = false,
    this.headerProfile = '',
  });

  final String cpf;
  final String senha;
  final String targetUrl;
  final String webhookUrl;
  final List<String> successMarkers;
  final List<String> errorMarkers;
  final String captchaPath;
  final String loginPath;
  final String localCode;
  final String fieldCode;
  final String actionCode;
  final String schedule; // ex.: '08:45,13:00,14:20,18:00'
  final String scheduleDays; // ex.: '1,2,3,4,5'
  final String reminderDays;
  final String holidays; // ex.: '2026-01-01,2026-12-25'
  final String reminders; // horários de lembrete, ex.: '08:40,12:55'
  final bool remindersEnabled;
  final String headerProfile; // headers colados pelo usuário (cURL/HAR/linhas)

  /// Cria a partir de mapa (SharedPreferences / env).
  factory ConfigData.fromMap(Map<String, String> map) {
    return ConfigData(
      cpf: map['CPF'] ?? '',
      senha: map['SENHA'] ?? '',
      targetUrl: (map['TARGET_URL'] ?? '').trim().isEmpty
          ? kDefaultTargetUrl
          : map['TARGET_URL']!,
      webhookUrl: map['WEBHOOK_URL'] ?? '',
      successMarkers: _parseMarkers(map['SUCCESS_MARKERS']),
      errorMarkers: _parseMarkers(map['ERROR_MARKERS']),
      captchaPath: map['CAPTCHA_PATH'] ?? '/captcha.asp',
      loginPath: map['LOGIN_PATH'] ?? '/default.asp',
      localCode: map['LOCAL_CODE'] ?? '5469',
      fieldCode: map['FIELD_CODE'] ?? '2',
      actionCode: map['ACTION_CODE'] ?? '1',
      schedule: map['SCHEDULE'] ?? '',
      holidays: map['HOLIDAYS'] ?? '',
      scheduleDays: map['SCHEDULE_DAYS'] ?? kDefaultWeekdays,
      reminderDays: map['REMINDER_DAYS'] ?? kDefaultWeekdays,
      reminders: map['REMINDERS'] ?? '',
      remindersEnabled: (map['REMINDERS_ENABLED'] ?? '') == 'true',
      headerProfile: map['HEADER_PROFILE'] ?? '',
    );
  }

  static List<String> _parseMarkers(String? value) {
    if (value == null || value.isEmpty) return const [];
    return value.split(',').map((e) => e.trim()).where((e) => e.isNotEmpty).toList();
  }

  Map<String, String> toMap() {
    return {
      'CPF': cpf,
      'SENHA': senha,
      'TARGET_URL': targetUrl,
      'WEBHOOK_URL': webhookUrl,
      'SUCCESS_MARKERS': successMarkers.join(','),
      'ERROR_MARKERS': errorMarkers.join(','),
      'CAPTCHA_PATH': captchaPath,
      'LOGIN_PATH': loginPath,
      'LOCAL_CODE': localCode,
      'FIELD_CODE': fieldCode,
      'ACTION_CODE': actionCode,
      'SCHEDULE': schedule,
      'HOLIDAYS': holidays,
      'SCHEDULE_DAYS': scheduleDays,
      'REMINDER_DAYS': reminderDays,
      'REMINDERS': reminders,
      'REMINDERS_ENABLED': remindersEnabled ? 'true' : 'false',
      'HEADER_PROFILE': headerProfile,
    };
  }

  ConfigData copyWith({
    String? cpf,
    String? senha,
    String? targetUrl,
    String? webhookUrl,
    List<String>? successMarkers,
    List<String>? errorMarkers,
    String? captchaPath,
    String? loginPath,
    String? localCode,
    String? fieldCode,
    String? actionCode,
    String? schedule,
    String? holidays,
    String? scheduleDays,
    String? reminderDays,
    String? reminders,
    bool? remindersEnabled,
    String? headerProfile,
  }) {
    return ConfigData(
      cpf: cpf ?? this.cpf,
      senha: senha ?? this.senha,
      targetUrl: targetUrl ?? this.targetUrl,
      webhookUrl: webhookUrl ?? this.webhookUrl,
      successMarkers: successMarkers ?? this.successMarkers,
      errorMarkers: errorMarkers ?? this.errorMarkers,
      captchaPath: captchaPath ?? this.captchaPath,
      loginPath: loginPath ?? this.loginPath,
      localCode: localCode ?? this.localCode,
      fieldCode: fieldCode ?? this.fieldCode,
      actionCode: actionCode ?? this.actionCode,
      schedule: schedule ?? this.schedule,
      holidays: holidays ?? this.holidays,
      scheduleDays: scheduleDays ?? this.scheduleDays,
      reminderDays: reminderDays ?? this.reminderDays,
      reminders: reminders ?? this.reminders,
      remindersEnabled: remindersEnabled ?? this.remindersEnabled,
      headerProfile: headerProfile ?? this.headerProfile,
    );
  }

  /// Valida campos obrigatórios para execução.
  bool get isValidForExecution =>
      cpf.isNotEmpty && senha.isNotEmpty && targetUrl.isNotEmpty;

  /// Retorna horários parseados da agenda recorrente.
  List<DailyTime> get parsedScheduleTimes => DailyTime.parse(schedule);

  /// Retorna feriados parseados.
  Set<DateTime> get parsedHolidays => Holiday.parse(holidays);

  /// Horários de lembrete parseados.
  List<DailyTime> get parsedReminderTimes => DailyTime.parse(reminders);

  Set<int> get parsedScheduleDays => parseWeekdays(scheduleDays);

  Set<int> get parsedReminderDays => parseWeekdays(reminderDays);
}

/// Par (hora, minuto) para agenda diária recorrente.
class DailyTime implements Comparable<DailyTime> {
  const DailyTime(this.hour, this.minute);

  final int hour; // 0-23
  final int minute; // 0-59

  static List<DailyTime> parse(String value) {
    if (value.isEmpty) return const [];
    final set = <DailyTime>{};
    for (final part in value.split(',')) {
      final trimmed = part.trim();
      if (trimmed.isEmpty) continue;
      final parts = trimmed.split(':');
      if (parts.length != 2) continue;
      final h = int.tryParse(parts[0]);
      final m = int.tryParse(parts[1]);
      if (h != null && m != null && h >= 0 && h <= 23 && m >= 0 && m <= 59) {
        set.add(DailyTime(h, m));
      }
    }
    final list = set.toList();
    list.sort();
    return list;
  }

  @override
  int compareTo(DailyTime other) {
    final diff = hour - other.hour;
    if (diff != 0) return diff;
    return minute - other.minute;
  }

  @override
  bool operator ==(Object other) =>
      identical(this, other) ||
      other is DailyTime && hour == other.hour && minute == other.minute;

  @override
  int get hashCode => Object.hash(hour, minute);

  @override
  String toString() => '${hour.toString().padLeft(2, '0')}:${minute.toString().padLeft(2, '0')}';

  DateTime todayAt({DateTime? base}) {
    final now = base ?? DateTime.now();
    return DateTime(now.year, now.month, now.day, hour, minute);
  }
}

/// Feriado (apenas data, sem hora).
class Holiday {
  const Holiday(this.date);

  final DateTime date; // date part only (time = 00:00:00)

  static Set<DateTime> parse(String value) {
    if (value.isEmpty) return const {};
    final set = <DateTime>{};
    for (final part in value.split(',')) {
      final trimmed = part.trim();
      if (trimmed.isEmpty) continue;
      try {
        final dt = DateTime.parse(trimmed);
        set.add(DateTime(dt.year, dt.month, dt.day));
      } on FormatException {
        // feriado inválido: ignora a entrada
      }
    }
    return set;
  }
}
