// lib/core/agenda.dart
// Agendamentos one-shot (dia + hora) — port de core/agenda.py.
// Persiste em SharedPreferences (JSON) em vez de arquivo JSON + lock.

import 'dart:convert';
import 'package:shared_preferences/shared_preferences.dart';
import 'models.dart';

const String _kAgendaKey = 'nexus_agenda_v1';

/// Carrega todos os agendamentos do armazenamento.
Future<List<Schedule>> loadSchedules() async {
  final prefs = await SharedPreferences.getInstance();
  final jsonStr = prefs.getString(_kAgendaKey);
  if (jsonStr == null || jsonStr.isEmpty) return [];

  try {
    final list = jsonDecode(jsonStr) as List;
    return list.map((e) => Schedule.fromJson(e as Map<String, dynamic>)).toList();
  } on FormatException {
    return [];
  }
}

/// Salva a lista completa de agendamentos (atômico via rewrite).
Future<void> _saveSchedules(List<Schedule> schedules) async {
  final prefs = await SharedPreferences.getInstance();
  final jsonStr = jsonEncode(schedules.map((s) => s.toJson()).toList());
  await prefs.setString(_kAgendaKey, jsonStr);
}

/// Adiciona um novo agendamento one-shot.
Future<Schedule> addSchedule(DateTime dateTime) async {
  final schedules = await loadSchedules();
  final now = DateTime.now();
  final schedule = Schedule(
    id: _generateId(),
    dateTime: dateTime,
    createdAt: now,
  );
  schedules.add(schedule);
  await _saveSchedules(schedules);
  return schedule;
}

/// Remove agendamento por ID.
Future<bool> removeSchedule(String id) async {
  final schedules = await loadSchedules();
  final before = schedules.length;
  schedules.removeWhere((s) => s.id == id);
  if (schedules.length < before) {
    await _saveSchedules(schedules);
    return true;
  }
  return false;
}

/// Marca como disparados os agendamentos pendentes cujo horário chegou.
/// Retorna lista dos que foram marcados (para que o chamador dispare).
/// Operação atômica: carrega, marca, salva.
Future<List<Schedule>> claimDue({DateTime? now}) async {
  final reference = now ?? DateTime.now();
  final schedules = await loadSchedules();
  var changed = false;
  final claimed = <Schedule>[];

  for (final s in schedules) {
    if (s.status != 'pending') continue;
    if (s.dateTime.isBefore(reference) || s.dateTime.isAtSameMomentAs(reference)) {
      final updated = s.copyWith(status: 'fired', firedAt: reference);
      claimed.add(updated);
      // Substitui na lista
      final idx = schedules.indexWhere((x) => x.id == s.id);
      if (idx >= 0) schedules[idx] = updated;
      changed = true;
    }
  }

  if (changed) {
    await _saveSchedules(schedules);
  }
  return claimed;
}

/// Gera ID simples (timestamp + random) — substitui UUID.
String _generateId() {
  final now = DateTime.now();
  final ms = now.millisecondsSinceEpoch;
  final rand = (ms * 1000 + (now.microsecond % 1000)).toRadixString(16);
  return rand;
}
