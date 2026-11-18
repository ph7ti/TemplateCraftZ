// test/core/alarms_test.dart
// Cálculo do próximo alarme de batimento (parte pura, sem plugin).

import 'package:flutter_test/flutter_test.dart';

import 'package:app_android/core/alarms.dart';
import 'package:app_android/core/models.dart';

Schedule _schedule(DateTime when, {String status = 'pending'}) => Schedule(
      id: when.microsecondsSinceEpoch.toString(),
      dateTime: when,
      createdAt: DateTime(2026, 1, 1),
      status: status,
    );

void main() {
  test('sem agenda e sem pendências não há alarme', () {
    expect(nextAlarmTime(const ConfigData(), const [], now: DateTime(2026, 1, 5, 8)), isNull);
  });

  test('usa a agenda recorrente quando não há agendamento pontual', () {
    const config = ConfigData(schedule: '09:00');
    final when = nextAlarmTime(config, const [], now: DateTime(2026, 1, 5, 8));

    expect(when, DateTime(2026, 1, 5, 9));
  });

  test('escolhe o agendamento pontual quando ele vem antes', () {
    const config = ConfigData(schedule: '18:00');
    final pending = [_schedule(DateTime(2026, 1, 5, 10, 30))];

    final when = nextAlarmTime(config, pending, now: DateTime(2026, 1, 5, 8));

    expect(when, DateTime(2026, 1, 5, 10, 30));
  });

  test('escolhe a agenda recorrente quando ela vem antes', () {
    const config = ConfigData(schedule: '09:00');
    final pending = [_schedule(DateTime(2026, 1, 5, 15))];

    final when = nextAlarmTime(config, pending, now: DateTime(2026, 1, 5, 8));

    expect(when, DateTime(2026, 1, 5, 9));
  });

  test('ignora agendamentos já disparados ou no passado', () {
    final pending = [
      _schedule(DateTime(2026, 1, 5, 7), status: 'fired'),
      _schedule(DateTime(2026, 1, 5, 7, 30)),
    ];

    final when = nextAlarmTime(const ConfigData(), pending, now: DateTime(2026, 1, 5, 8));

    expect(when, isNull);
  });

  test('respeita os dias escolhidos na agenda', () {
    // Sábado, com apenas sábado e domingo ativos.
    const config = ConfigData(schedule: '09:00', scheduleDays: '6,7');

    final when = nextAlarmTime(config, const [], now: DateTime(2026, 1, 9, 20));

    expect(when, DateTime(2026, 1, 10, 9));
  });

  test('pula feriado', () {
    const config = ConfigData(schedule: '09:00', holidays: '2026-01-05');

    final when = nextAlarmTime(config, const [], now: DateTime(2026, 1, 5, 8));

    expect(when, DateTime(2026, 1, 6, 9));
  });
}
