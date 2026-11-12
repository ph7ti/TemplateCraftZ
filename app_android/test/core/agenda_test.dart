// test/core/agenda_test.dart
// Testes para agenda.dart

import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:app_android/core/agenda.dart';
import 'package:app_android/core/models.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() {
    SharedPreferences.setMockInitialValues({});
  });

  test('loadSchedules vazio inicialmente', () async {
    final schedules = await loadSchedules();
    expect(schedules, isEmpty);
  });

  test('addSchedule cria e persiste', () async {
    final dt = DateTime(2026, 1, 20, 14, 30);
    final s = await addSchedule(dt);
    expect(s.dateTime, dt);
    expect(s.status, 'pending');
    expect(s.firedAt, isNull);

    final loaded = await loadSchedules();
    expect(loaded.length, 1);
    expect(loaded.first.id, s.id);
  });

  test('removeSchedule remove por ID', () async {
    final s = await addSchedule(DateTime(2026, 1, 20, 14, 30));
    final removed = await removeSchedule(s.id);
    expect(removed, isTrue);

    final loaded = await loadSchedules();
    expect(loaded, isEmpty);
  });

  test('removeSchedule retorna false se ID inexistente', () async {
    final removed = await removeSchedule('inexistente');
    expect(removed, isFalse);
  });

  test('claimDue marca agendamentos passados como fired', () async {
    final now = DateTime(2026, 1, 20, 15, 0);
    await addSchedule(now.subtract(Duration(hours: 1))); // passado
    await addSchedule(now.add(Duration(hours: 1))); // futuro

    final claimed = await claimDue(now: now);
    expect(claimed.length, 1);
    expect(claimed.first.status, 'fired');
    expect(claimed.first.firedAt, now);

    // Verifica persistência
    final loaded = await loadSchedules();
    final fired = loaded.firstWhere((s) => s.status == 'fired');
    expect(fired.firedAt, now);
  });

  test('claimDue não mexe em agendamentos já fired ou error', () async {
    final now = DateTime(2026, 1, 20, 15, 0);
    final prefs = await SharedPreferences.getInstance();

    // Um agendamento já disparado e outro ainda pendente com horário passado
    await prefs.setString('nexus_agenda_v1', jsonEncode([
      Schedule(
        id: 'fired-1',
        dateTime: now.subtract(const Duration(hours: 2)),
        createdAt: now.subtract(const Duration(days: 1)),
        status: 'fired',
        firedAt: now.subtract(const Duration(hours: 2)),
      ).toJson(),
      Schedule(
        id: 'pending-1',
        dateTime: now.subtract(const Duration(hours: 1)),
        createdAt: now.subtract(const Duration(days: 1)),
      ).toJson(),
    ]));

    final claimed = await claimDue(now: now);

    // Só o pendente deve ser reivindicado
    expect(claimed.length, 1);
    expect(claimed.single.id, 'pending-1');
  });

  test('claimDue ignora status error', () async {
    final now = DateTime(2026, 1, 20, 15, 0);
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('nexus_agenda_v1', jsonEncode([
      Schedule(id: 'e1', dateTime: now.subtract(Duration(hours: 1)), createdAt: now, status: 'error').toJson(),
    ]));

    final claimed = await claimDue(now: now);
    expect(claimed, isEmpty);
  });
}
