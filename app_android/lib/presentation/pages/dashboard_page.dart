// lib/presentation/pages/dashboard_page.dart
// Réplica fiel da tela web: Ações, Agendamentos (dia e horário) e Últimos registros.

import 'dart:async';

import 'package:flutter/material.dart';

import '../../core/alarms.dart';
import '../../core/models.dart';
import '../../core/reminders.dart';
import '../../core/store.dart';
import '../widgets/app_card.dart';
import 'config_page.dart';

class DashboardPage extends StatefulWidget {
  const DashboardPage({super.key, this.enableTicker = true});

  /// Verificação periódica da agenda enquanto o app está aberto.
  /// Desligada nos testes para não deixar timers pendentes.
  final bool enableTicker;

  @override
  State<DashboardPage> createState() => _DashboardPageState();
}

class _DashboardPageState extends State<DashboardPage> {
  final TextEditingController _minutesController =
      TextEditingController(text: '5');
  final TextEditingController _dateController =
      TextEditingController(text: _todayLabel());
  final TextEditingController _timeController =
      TextEditingController(text: '08:45');

  List<LogEntry> _logs = const [];
  List<Schedule> _schedules = const [];
  bool _busy = false;
  String? _feedback;
  String? _stage;
  Timer? _ticker;

  @override
  void initState() {
    super.initState();
    _reload();
    // Enquanto o app está aberto, verifica a agenda a cada 30s.
    if (widget.enableTicker) {
      _ticker = Timer.periodic(const Duration(seconds: 30), (_) => _tick());
      WidgetsBinding.instance.addPostFrameCallback((_) => _initReminders());
    }
  }

  Future<void> _initReminders() async {
    // Inicialização preguiçosa e protegida: falha do plugin não derruba o app.
    final service = ReminderService.instance;
    service.prompt.addListener(_onReminderPrompt);

    final ok = await service.ensureInitialized();
    if (!ok) return;

    final launched = await service.launchedFromNotification();
    if (launched && mounted) {
      await _showReminderDialog();
    }

    // Agenda o próximo batimento mesmo com o app fechado.
    await reschedulePunchAlarm();
  }

  void _onReminderPrompt() {
    if (mounted) _showReminderDialog();
  }

  /// Lembrete: bater agora, adiar 15, bater em... ou ignorar.
  Future<void> _showReminderDialog() async {
    final choice = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Hora do ponto'),
        content: const Text('O que você quer fazer agora?'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, 'ignore'),
            child: const Text('Ignorar'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(ctx, 'snooze'),
            child: const Text('Adiar 15 min'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(ctx, 'custom'),
            child: const Text('Bater em...'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, 'now'),
            child: const Text('Bater agora'),
          ),
        ],
      ),
    );

    switch (choice) {
      case 'now':
        await _sendNow(dryRun: false);
        break;
      case 'snooze':
        await ReminderService.instance.snooze(const Duration(minutes: 15));
        _notify('Lembrete adiado por 15 minutos.');
        break;
      case 'custom':
        await _showCustomDelayDialog();
        break;
      default:
        break;
    }
  }

  /// "Bater em ..." com valores pré-definidos.
  Future<void> _showCustomDelayDialog() async {
    int? selected;
    final minutes = await showDialog<int>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setLocal) => AlertDialog(
          title: const Text('Bater em...'),
          content: Wrap(
            spacing: 8,
            runSpacing: 8,
            children: kReminderPresets
                .map(
                  (m) => ChoiceChip(
                    label: Text('$m min'),
                    selected: selected == m,
                    onSelected: (_) => setLocal(() => selected = m),
                  ),
                )
                .toList(),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('Cancelar'),
            ),
            FilledButton(
              onPressed:
                  selected == null ? null : () => Navigator.pop(ctx, selected),
              child: const Text('Confirmar'),
            ),
          ],
        ),
      ),
    );

    if (minutes == null) return;

    await AppStore.instance.addSchedule(
      DateTime.now().add(Duration(minutes: minutes)),
    );
    await ReminderService.instance.snooze(Duration(minutes: minutes));
    _notify('Ponto agendado para daqui a $minutes minutos.');
    await reschedulePunchAlarm();
    await _reload();
  }

  @override
  void dispose() {
    ReminderService.instance.prompt.removeListener(_onReminderPrompt);
    _ticker?.cancel();
    _minutesController.dispose();
    _dateController.dispose();
    _timeController.dispose();
    super.dispose();
  }

  Future<void> _tick() async {
    if (_busy) return;
    try {
      final fired = await AppStore.instance.runDueCheck();
      if (fired > 0) {
        _notify('$fired execução(ões) agendada(s) realizada(s).');
        await _reload();
        await reschedulePunchAlarm();
      }
    } catch (error) {
      _notify('Falha ao verificar agenda: $error');
    }
  }

  static String _todayLabel() {
    final now = DateTime.now();
    return '${now.day.toString().padLeft(2, '0')}/'
        '${now.month.toString().padLeft(2, '0')}/${now.year}';
  }

  Future<void> _reload() async {
    final logs = await AppStore.instance.readLogs(limit: 20);
    final schedules = await AppStore.instance.pendingSchedules();
    if (!mounted) return;
    setState(() {
      _logs = logs;
      _schedules = schedules;
    });
  }

  void _notify(String message) {
    if (!mounted) return;
    setState(() => _feedback = message);
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(message)));
  }

  Future<void> _sendNow({required bool dryRun}) async {
    setState(() {
      _busy = true;
      _stage = null;
    });
    try {
      final result = await AppStore.instance.submit(
        dryRun: dryRun,
        onStage: (stage) {
          if (!mounted) return;
          setState(() => _stage = _stageLabel(stage));
        },
      );
      _notify(result);
    } catch (error) {
      _notify('Falha inesperada: $error');
    } finally {
      if (mounted) {
        setState(() {
          _busy = false;
          _stage = null;
        });
      }
      await _reload();
    }
  }

  static String _stageLabel(String stage) {
    switch (stage) {
      case 'captcha':
        return 'Obtendo captcha…';
      case 'login':
        return 'Enviando login…';
      case 'avaliacao':
        return 'Avaliando resultado…';
      default:
        return stage;
    }
  }

  Future<void> _scheduleMinutes() async {
    final minutes = int.tryParse(_minutesController.text.trim());
    if (minutes == null || minutes <= 0) {
      _notify('Informe um número de minutos maior que zero.');
      return;
    }
    final when = DateTime.now().add(Duration(minutes: minutes));
    await AppStore.instance.addSchedule(when);
    _notify('Envio agendado para ${_formatDateTime(when)}.');
    await reschedulePunchAlarm();
    await _reload();
  }

  Future<void> _scheduleDate() async {
    final parts = _dateController.text.trim().split('/');
    final timeParts = _timeController.text.trim().split(':');
    if (parts.length != 3 || timeParts.length != 2) {
      _notify('Data ou hora inválida.');
      return;
    }
    final day = int.tryParse(parts[0]);
    final month = int.tryParse(parts[1]);
    final year = int.tryParse(parts[2]);
    final hour = int.tryParse(timeParts[0]);
    final minute = int.tryParse(timeParts[1]);

    if (day == null ||
        month == null ||
        year == null ||
        hour == null ||
        minute == null) {
      _notify('Data ou hora inválida.');
      return;
    }

    final when = DateTime(year, month, day, hour, minute);
    if (!when.isAfter(DateTime.now())) {
      _notify('O horário informado já passou.');
      return;
    }

    await AppStore.instance.addSchedule(when);
    _notify('Agendamento criado para ${_formatDateTime(when)}.');
    await reschedulePunchAlarm();
    await _reload();
  }

  Future<void> _pickDate() async {
    final now = DateTime.now();
    final picked = await showDatePicker(
      context: context,
      initialDate: now,
      firstDate: now,
      lastDate: now.add(const Duration(days: 365)),
    );
    if (picked != null) {
      _dateController.text = '${picked.day.toString().padLeft(2, '0')}/'
          '${picked.month.toString().padLeft(2, '0')}/${picked.year}';
    }
  }

  Future<void> _pickTime() async {
    final picked = await showTimePicker(
      context: context,
      initialTime: const TimeOfDay(hour: 8, minute: 45),
    );
    if (picked != null) {
      _timeController.text = '${picked.hour.toString().padLeft(2, '0')}:'
          '${picked.minute.toString().padLeft(2, '0')}';
    }
  }

  static String _formatDateTime(DateTime dt) {
    return '${dt.day.toString().padLeft(2, '0')}/'
        '${dt.month.toString().padLeft(2, '0')}/${dt.year} '
        '${dt.hour.toString().padLeft(2, '0')}:'
        '${dt.minute.toString().padLeft(2, '0')}';
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(
        title: const Text(
          'Nexus | Ponto Digital',
          style: TextStyle(fontWeight: FontWeight.w700),
        ),
        actions: [
          TextButton(
            onPressed: () async {
              await Navigator.of(context).push(
                MaterialPageRoute<void>(builder: (_) => const ConfigPage()),
              );
              await _reload();
            },
            child: const Text('Configurar'),
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _reload,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
          children: [
            // ---------------- Ações ----------------
            AppCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const SectionTitle('Ações'),
                  const SizedBox(height: 16),
                  Row(
                    children: [
                      Expanded(
                        child: FilledButton(
                          onPressed: _busy ? null : () => _sendNow(dryRun: false),
                          style: FilledButton.styleFrom(
                            minimumSize: const Size.fromHeight(52),
                          ),
                          child: _busy
                              ? const SizedBox(
                                  height: 20,
                                  width: 20,
                                  child: CircularProgressIndicator(strokeWidth: 2),
                                )
                              : const Text('Enviar agora'),
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: OutlinedButton(
                          onPressed: _busy ? null : () => _sendNow(dryRun: true),
                          style: OutlinedButton.styleFrom(
                            minimumSize: const Size.fromHeight(52),
                          ),
                          child: const Text('Dry-run'),
                        ),
                      ),
                    ],
                  ),
                  if (_stage != null) ...[
                    const SizedBox(height: 12),
                    Row(
                      children: [
                        const SizedBox(
                          height: 14,
                          width: 14,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            _stage!,
                            style: theme.textTheme.bodySmall?.copyWith(
                              color: theme.colorScheme.onSurfaceVariant,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ],
                  const SizedBox(height: 20),
                  Text(
                    'Agendar envio (em minutos)',
                    style: theme.textTheme.bodyMedium?.copyWith(
                      color: theme.colorScheme.onSurfaceVariant,
                    ),
                  ),
                  const SizedBox(height: 8),
                  Row(
                    children: [
                      Expanded(
                        child: TextField(
                          controller: _minutesController,
                          keyboardType: TextInputType.number,
                          decoration: const InputDecoration(
                            border: OutlineInputBorder(),
                            isDense: true,
                          ),
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: FilledButton(
                          onPressed: _busy ? null : _scheduleMinutes,
                          style: FilledButton.styleFrom(
                            minimumSize: const Size.fromHeight(48),
                          ),
                          child: const Text('Agendar'),
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
            const SizedBox(height: 16),

            // ---------------- Agendamentos ----------------
            AppCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const SectionTitle('Agendamentos (dia e horário)'),
                  const SizedBox(height: 16),
                  Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Expanded(
                        flex: 4,
                        child: _LabeledField(
                          label: 'Data',
                          child: TextField(
                            controller: _dateController,
                            readOnly: true,
                            onTap: _pickDate,
                            decoration: const InputDecoration(
                              border: OutlineInputBorder(),
                              isDense: true,
                              suffixIcon: Icon(Icons.calendar_today, size: 18),
                            ),
                          ),
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        flex: 3,
                        child: _LabeledField(
                          label: 'Hora',
                          child: TextField(
                            controller: _timeController,
                            readOnly: true,
                            onTap: _pickTime,
                            decoration: const InputDecoration(
                              border: OutlineInputBorder(),
                              isDense: true,
                              suffixIcon: Icon(Icons.access_time, size: 18),
                            ),
                          ),
                        ),
                      ),
                      const SizedBox(width: 8),
                      Padding(
                        padding: const EdgeInsets.only(top: 22),
                        child: FilledButton(
                          onPressed: _busy ? null : _scheduleDate,
                          style: FilledButton.styleFrom(
                            minimumSize: const Size(96, 48),
                          ),
                          child: const Text('Agendar'),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 16),
                  if (_schedules.isEmpty)
                    Text(
                      'Nenhum agendamento pendente.',
                      style: theme.textTheme.bodyMedium?.copyWith(
                        color: theme.colorScheme.onSurfaceVariant,
                      ),
                    )
                  else
                    ..._schedules.map(
                      (s) => _ScheduleTile(
                        schedule: s,
                        onRemove: () async {
                          await AppStore.instance.removeSchedule(s.id);
                          await reschedulePunchAlarm();
                          await _reload();
                        },
                      ),
                    ),
                ],
              ),
            ),
            const SizedBox(height: 16),

            // ---------------- Últimos registros ----------------
            AppCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const SectionTitle('Últimos registros'),
                  const SizedBox(height: 12),
                  OutlinedButton(
                    onPressed: _reload,
                    style: OutlinedButton.styleFrom(
                      minimumSize: const Size.fromHeight(48),
                    ),
                    child: const Text('Atualizar logs'),
                  ),
                  const SizedBox(height: 12),
                  if (_logs.isEmpty)
                    Text(
                      'Nenhum registro ainda.',
                      style: theme.textTheme.bodyMedium?.copyWith(
                        color: theme.colorScheme.onSurfaceVariant,
                      ),
                    )
                  else
                    SingleChildScrollView(
                      scrollDirection: Axis.horizontal,
                      child: DataTable(
                        columnSpacing: 24,
                        headingRowHeight: 40,
                        dataRowMinHeight: 44,
                        dataRowMaxHeight: 64,
                        columns: const [
                          DataColumn(label: Text('Horário')),
                          DataColumn(label: Text('Status')),
                          DataColumn(label: Text('Resultado')),
                          DataColumn(label: Text('Mensagem')),
                        ],
                        rows: _logs
                            .map(
                              (log) => DataRow(
                                cells: [
                                  DataCell(
                                    SizedBox(
                                      width: 128,
                                      child: Text(
                                        log.localTime,
                                        maxLines: 2,
                                        overflow: TextOverflow.ellipsis,
                                        style: theme.textTheme.bodySmall,
                                      ),
                                    ),
                                  ),
                                  DataCell(Text(log.status)),
                                  DataCell(_OutcomeChip(log.outcome)),
                                  DataCell(
                                    SizedBox(
                                      width: 160,
                                      child: Text(
                                        log.message,
                                        maxLines: 2,
                                        overflow: TextOverflow.ellipsis,
                                        style: theme.textTheme.bodySmall,
                                      ),
                                    ),
                                  ),
                                ],
                              ),
                            )
                            .toList(),
                      ),
                    ),
                ],
              ),
            ),

            if (_feedback != null) ...[
              const SizedBox(height: 16),
              Text(
                _feedback!,
                textAlign: TextAlign.center,
                style: theme.textTheme.bodySmall?.copyWith(
                  color: theme.colorScheme.onSurfaceVariant,
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _LabeledField extends StatelessWidget {
  const _LabeledField({required this.label, required this.child});

  final String label;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: theme.textTheme.bodySmall?.copyWith(
            color: theme.colorScheme.onSurfaceVariant,
          ),
        ),
        const SizedBox(height: 4),
        child,
      ],
    );
  }
}

class _ScheduleTile extends StatelessWidget {
  const _ScheduleTile({required this.schedule, required this.onRemove});

  final Schedule schedule;
  final VoidCallback onRemove;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Row(
        children: [
          Icon(Icons.schedule, size: 18, color: theme.colorScheme.primary),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              '${_DashboardPageState._formatDateTime(schedule.dateTime)} · ${schedule.status}',
              style: theme.textTheme.bodyMedium,
            ),
          ),
          IconButton(
            onPressed: onRemove,
            icon: const Icon(Icons.close, size: 18),
            tooltip: 'Remover',
          ),
        ],
      ),
    );
  }
}

class _OutcomeChip extends StatelessWidget {
  const _OutcomeChip(this.outcome);

  final String outcome;

  @override
  Widget build(BuildContext context) {
    late final Color color;
    late final String label;

    switch (outcome) {
      case 'success':
        color = Colors.greenAccent;
        label = 'ok';
        break;
      case 'unknown':
        color = Colors.amber;
        label = 'incerto';
        break;
      case 'failure':
        color = Colors.redAccent;
        label = 'falha';
        break;
      default:
        color = Theme.of(context).colorScheme.onSurfaceVariant;
        label = outcome;
    }

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.2),
        borderRadius: BorderRadius.circular(10),
      ),
      child: Text(
        label,
        style: TextStyle(fontSize: 12, color: color),
      ),
    );
  }
}
