// lib/presentation/pages/agenda_page.dart
// Tela para agendamentos one-shot (dia + hora) — equivalente à aba "Agenda" da GUI Python.

import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

import '../../core/agenda.dart';
import '../../core/models.dart';
import '../widgets/action_button.dart';

class AgendaPage extends StatefulWidget {
  const AgendaPage({super.key});

  @override
  State<AgendaPage> createState() => _AgendaPageState();
}

class _AgendaPageState extends State<AgendaPage> {
  final _formKey = GlobalKey<FormState>();
  final _dateController = TextEditingController();
  final _timeController = TextEditingController();

  List<Schedule> _schedules = [];
  bool _isLoading = true;

  @override
  void initState() {
    super.initState();
    _loadSchedules();
  }

  Future<void> _loadSchedules() async {
    final schedules = await loadSchedules();
    if (!mounted) return;
    setState(() {
      _schedules = schedules;
      _isLoading = false;
    });
  }

  Future<void> _addSchedule() async {
    if (!_formKey.currentState!.validate()) return;

    final dateStr = _dateController.text;
    final timeStr = _timeController.text;

    DateTime dateTime;
    try {
      final dateParts = dateStr.split('/');
      final timeParts = timeStr.split(':');
      dateTime = DateTime(
        int.parse(dateParts[2]),
        int.parse(dateParts[1]),
        int.parse(dateParts[0]),
        int.parse(timeParts[0]),
        int.parse(timeParts[1]),
      );
    } catch (_) {
      _showSnack('Data/hora inválida');
      return;
    }

    if (dateTime.isBefore(DateTime.now())) {
      _showSnack('O horário informado já passou');
      return;
    }

    await addSchedule(dateTime);
    _dateController.clear();
    _timeController.clear();
    await _loadSchedules();
    _showSnack('Agendamento criado para ${DateFormat('dd/MM/yyyy HH:mm').format(dateTime)}');
  }

  Future<void> _removeSchedule(String id) async {
    await removeSchedule(id);
    await _loadSchedules();
    _showSnack('Agendamento removido');
  }

  void _showSnack(String msg) {
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg)));
  }

  Future<void> _pickDate() async {
    final date = await showDatePicker(
      context: context,
      initialDate: DateTime.now(),
      firstDate: DateTime.now(),
      lastDate: DateTime.now().add(const Duration(days: 365)),
    );
    if (date != null) {
      _dateController.text = DateFormat('dd/MM/yyyy').format(date);
    }
  }

  Future<void> _pickTime() async {
    final time = await showTimePicker(
      context: context,
      initialTime: TimeOfDay.now(),
    );
    if (time != null) {
      _timeController.text = time.format(context);
    }
  }

  String _formatStatus(String status) {
    switch (status) {
      case 'pending':
        return 'Pendente';
      case 'fired':
        return 'Disparado';
      case 'error':
        return 'Erro';
      default:
        return status;
    }
  }

  Color _statusColor(String status, ThemeData theme) {
    switch (status) {
      case 'pending':
        return theme.colorScheme.primary;
      case 'fired':
        return Colors.green;
      case 'error':
        return theme.colorScheme.error;
      default:
        return theme.colorScheme.onSurfaceVariant;
    }
  }

  @override
  void dispose() {
    _dateController.dispose();
    _timeController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    if (_isLoading) {
      return const Scaffold(body: Center(child: CircularProgressIndicator()));
    }

    return Scaffold(
      appBar: AppBar(
        title: const Text('Agenda (dia/hora)'),
        leading: IconButton(
          icon: const Icon(Icons.arrow_back),
          onPressed: () => Navigator.pop(context),
        ),
      ),
      body: Column(
        children: [
          // Formulário de adição
          Card(
            margin: const EdgeInsets.all(16),
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Form(
                key: _formKey,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Text('Novo Agendamento', style: theme.textTheme.titleMedium),
                    const SizedBox(height: 12),
                    Row(
                      children: [
                        Expanded(
                          child: TextFormField(
                            controller: _dateController,
                            readOnly: true,
                            decoration: const InputDecoration(
                              labelText: 'Data',
                              hintText: 'DD/MM/AAAA',
                              suffixIcon: Icon(Icons.calendar_today),
                            ),
                            onTap: _pickDate,
                            validator: (v) => v == null || v.isEmpty ? 'Selecione a data' : null,
                          ),
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: TextFormField(
                            controller: _timeController,
                            readOnly: true,
                            decoration: const InputDecoration(
                              labelText: 'Hora',
                              hintText: 'HH:MM',
                              suffixIcon: Icon(Icons.access_time),
                            ),
                            onTap: _pickTime,
                            validator: (v) => v == null || v.isEmpty ? 'Selecione a hora' : null,
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    ActionButton(
                      icon: Icons.add,
                      label: 'Adicionar Agendamento',
                      onPressed: _addSchedule,
                      expanded: true,
                    ),
                  ],
                ),
              ),
            ),
          ),

          // Lista de agendamentos
          Expanded(
            child: _schedules.isEmpty
                ? Center(
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        Icon(Icons.calendar_today, size: 64, color: theme.colorScheme.onSurfaceVariant.withValues(alpha: 0.3)),
                        const SizedBox(height: 16),
                        Text('Nenhum agendamento', style: theme.textTheme.titleMedium?.copyWith(color: theme.colorScheme.onSurfaceVariant)),
                        const SizedBox(height: 8),
                        Text('Adicione um agendamento acima', style: theme.textTheme.bodyMedium?.copyWith(color: theme.colorScheme.onSurfaceVariant)),
                      ],
                    ),
                  )
                : ListView.separated(
                    padding: const EdgeInsets.symmetric(horizontal: 16),
                    itemCount: _schedules.length,
                    separatorBuilder: (_, __) => const SizedBox(height: 8),
                    itemBuilder: (context, index) {
                      final s = _schedules[index];
                      final isPast = s.dateTime.isBefore(DateTime.now());
                      return Dismissible(
                        key: ValueKey(s.id),
                        direction: DismissDirection.endToStart,
                        background: Container(
                          alignment: Alignment.centerRight,
                          padding: const EdgeInsets.only(right: 20),
                          color: theme.colorScheme.errorContainer,
                          child: Icon(Icons.delete, color: theme.colorScheme.onErrorContainer),
                        ),
                        confirmDismiss: (direction) async {
                          return await showDialog<bool>(
                                context: context,
                                builder: (ctx) => AlertDialog(
                                  title: const Text('Remover agendamento?'),
                                  content: Text('${DateFormat('dd/MM/yyyy HH:mm').format(s.dateTime)}'),
                                  actions: [
                                    TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancelar')),
                                    FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Remover')),
                                  ],
                                ),
                              ) ??
                              false;
                        },
                        onDismissed: (_) => _removeSchedule(s.id),
                        child: Card(
                          color: isPast ? theme.colorScheme.surfaceContainerHighest : null,
                          child: ListTile(
                            leading: CircleAvatar(
                              backgroundColor: _statusColor(s.status, theme).withValues(alpha: 0.2),
                              child: Icon(
                                s.status == 'pending' ? Icons.schedule : s.status == 'fired' ? Icons.check_circle : Icons.error,
                                color: _statusColor(s.status, theme),
                              ),
                            ),
                            title: Text(
                              DateFormat('EEEE, dd/MM/yyyy HH:mm', 'pt_BR').format(s.dateTime),
                              style: theme.textTheme.titleSmall?.copyWith(
                                fontWeight: FontWeight.w600,
                                color: isPast ? theme.colorScheme.onSurfaceVariant : null,
                              ),
                            ),
                            subtitle: Text(
                              'Status: ${_formatStatus(s.status)}',
                              style: TextStyle(color: _statusColor(s.status, theme)),
                            ),
                            trailing: s.status == 'fired' && s.firedAt != null
                                ? Text(
                                    'Disparado: ${DateFormat('HH:mm:ss').format(s.firedAt!)}',
                                    style: theme.textTheme.bodySmall,
                                  )
                                : null,
                          ),
                        ),
                      );
                    },
                  ),
          ),
        ],
      ),
    );
  }
}
