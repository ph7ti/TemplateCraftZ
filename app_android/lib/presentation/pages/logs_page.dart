// lib/presentation/pages/logs_page.dart
// Tela de visualização de logs — equivalente a --log no CLI.

import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

import '../../core/logger.dart';
import '../../core/models.dart';
import '../widgets/action_button.dart';

class LogsPage extends StatefulWidget {
  const LogsPage({super.key});

  @override
  State<LogsPage> createState() => _LogsPageState();
}

class _LogsPageState extends State<LogsPage> {
  final Logger _logger = Logger.instance;

  List<LogEntry> _logs = [];
  bool _isLoading = true;
  int _limit = 50;

  @override
  void initState() {
    super.initState();
    _loadLogs();
  }

  Future<void> _loadLogs() async {
    final logs = await _logger.read(limit: _limit);
    if (!mounted) return;
    setState(() {
      _logs = logs;
      _isLoading = false;
    });
  }

  Future<void> _clearLogs() async {
    final confirm = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Limpar todos os logs?'),
        content: const Text('Esta ação não pode ser desfeita.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancelar')),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, true),
            style: FilledButton.styleFrom(backgroundColor: Theme.of(ctx).colorScheme.error),
            child: const Text('Limpar'),
          ),
        ],
      ),
    );

    if (confirm == true) {
      // Como o logger escreve em arquivos CSV, não há API de limpeza direta.
      // Para MVP, apenas recarrega (arquivos permanecem).
      _showSnack('Logs mantidos no armazenamento; use gerenciador de arquivos para limpar');
    }
  }

  void _showSnack(String msg) {
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg)));
  }

  String _formatTimestamp(String iso) {
    try {
      final dt = DateTime.parse(iso);
      return DateFormat('dd/MM/yyyy HH:mm:ss').format(dt);
    } catch (_) {
      return iso;
    }
  }

  Color _statusColor(String status, ThemeData theme) {
    switch (status) {
      case 'ok':
        return Colors.green;
      case 'falha':
        return theme.colorScheme.error;
      case 'webhook':
        return theme.colorScheme.primary;
      case 'skip':
        return theme.colorScheme.onSurfaceVariant;
      default:
        return theme.colorScheme.onSurfaceVariant;
    }
  }

  IconData _statusIcon(String status) {
    switch (status) {
      case 'ok':
        return Icons.check_circle;
      case 'falha':
        return Icons.error;
      case 'webhook':
        return Icons.webhook;
      case 'skip':
        return Icons.skip_next;
      default:
        return Icons.help;
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    if (_isLoading) {
      return const Scaffold(body: Center(child: CircularProgressIndicator()));
    }

    return Scaffold(
      appBar: AppBar(
        title: const Text('Logs'),
        leading: IconButton(
          icon: const Icon(Icons.arrow_back),
          onPressed: () => Navigator.pop(context),
        ),
        actions: [
          PopupMenuButton<int>(
            initialValue: _limit,
            onSelected: (value) {
              setState(() => _limit = value);
              _loadLogs();
            },
            itemBuilder: (ctx) => [
              const PopupMenuItem(value: 20, child: Text('Últimos 20')),
              const PopupMenuItem(value: 50, child: Text('Últimos 50')),
              const PopupMenuItem(value: 100, child: Text('Últimos 100')),
              const PopupMenuItem(value: 200, child: Text('Últimos 200')),
            ],
            child: Padding(
              padding: const EdgeInsets.all(8),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(Icons.filter_list, size: 20),
                  const SizedBox(width: 4),
                  Text('$_limit'),
                ],
              ),
            ),
          ),
          IconButton(
            icon: const Icon(Icons.refresh),
            onPressed: _loadLogs,
            tooltip: 'Atualizar',
          ),
          IconButton(
            icon: const Icon(Icons.delete_sweep),
            onPressed: _clearLogs,
            tooltip: 'Limpar logs',
          ),
        ],
      ),
      body: _logs.isEmpty
          ? Center(
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  Icon(Icons.history, size: 64, color: theme.colorScheme.onSurfaceVariant.withValues(alpha: 0.3)),
                  const SizedBox(height: 16),
                  Text('Nenhum log encontrado', style: theme.textTheme.titleMedium?.copyWith(color: theme.colorScheme.onSurfaceVariant)),
                  const SizedBox(height: 8),
                  Text('Os logs aparecem após execuções', style: theme.textTheme.bodyMedium?.copyWith(color: theme.colorScheme.onSurfaceVariant)),
                ],
              ),
            )
          : ListView.separated(
              padding: const EdgeInsets.all(16),
              itemCount: _logs.length,
              separatorBuilder: (_, __) => const SizedBox(height: 8),
              itemBuilder: (context, index) {
                final log = _logs[index];
                final color = _statusColor(log.status, theme);
                final icon = _statusIcon(log.status);

                return Card(
                  child: ExpansionTile(
                    leading: CircleAvatar(
                      backgroundColor: color.withValues(alpha: 0.2),
                      child: Icon(icon, color: color, size: 20),
                    ),
                    title: Text(
                      log.status == 'ok' ? 'Sucesso' : log.status == 'falha' ? 'Falha' : log.status == 'webhook' ? 'Webhook' : 'Ignorado',
                      style: theme.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w600, color: color),
                    ),
                    subtitle: Text(
                      '${_formatTimestamp(log.localTime)} • Tentativas: ${log.attempts}',
                      style: theme.textTheme.bodySmall,
                    ),
                    trailing: Chip(
                      label: Text(log.outcome, style: theme.textTheme.labelSmall),
                      backgroundColor: log.outcome == 'success'
                          ? Colors.green.withValues(alpha: 0.2)
                          : log.outcome == 'failure'
                              ? theme.colorScheme.errorContainer
                              : theme.colorScheme.surfaceContainerHighest,
                    ),
                    children: [
                      Padding(
                        padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text('Mensagem:', style: theme.textTheme.labelSmall),
                            const SizedBox(height: 4),
                            SelectableText(
                              log.message,
                              style: theme.textTheme.bodySmall?.copyWith(fontFamily: 'monospace'),
                            ),
                            const SizedBox(height: 12),
                            Row(
                              children: [
                                _InfoChip(label: 'UTC', value: log.timestampUtc),
                                const SizedBox(width: 8),
                                _InfoChip(label: 'Local', value: log.localTime),
                                const SizedBox(width: 8),
                                _InfoChip(label: 'Webhook', value: log.webhookOk),
                              ],
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                );
              },
            ),
    );
  }
}

class _InfoChip extends StatelessWidget {
  const _InfoChip({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Chip(
      label: Text('$label: $value', style: theme.textTheme.labelSmall),
      visualDensity: VisualDensity.compact,
    );
  }
}
