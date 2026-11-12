// lib/presentation/widgets/status_card.dart
// Card de status do sistema.

import 'package:flutter/material.dart';
import '../../core/models.dart';

class StatusCard extends StatelessWidget {
  const StatusCard({
    super.key,
    required this.title,
    required this.configured,
    this.lastLog,
    this.onConfigTap,
  });

  final String title;
  final bool configured;
  final LogEntry? lastLog;
  final VoidCallback? onConfigTap;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final color = configured ? Colors.green : theme.colorScheme.error;

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(
                  configured ? Icons.check_circle : Icons.error_outline,
                  color: color,
                  size: 28,
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Text(
                    title,
                    style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w600),
                  ),
                ),
                if (!configured && onConfigTap != null)
                  TextButton.icon(
                    onPressed: onConfigTap,
                    icon: const Icon(Icons.settings, size: 18),
                    label: const Text('Configurar'),
                  ),
              ],
            ),
            const SizedBox(height: 12),
            Text(
              configured
                  ? 'Sistema pronto para bater ponto. Use os botões abaixo.'
                  : 'Configure CPF, SENHA e URL do sistema de ponto nas configurações.',
              style: theme.textTheme.bodyMedium?.copyWith(
                color: theme.colorScheme.onSurfaceVariant,
              ),
            ),
            if (lastLog != null) ...[
              const Divider(height: 24),
              Text('Última execução', style: theme.textTheme.labelMedium),
              const SizedBox(height: 8),
              _LogSummary(log: lastLog!),
            ],
          ],
        ),
      ),
    );
  }
}

class _LogSummary extends StatelessWidget {
  const _LogSummary({required this.log});

  final LogEntry log;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isOk = log.status == 'ok';

    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: isOk ? Colors.green.withValues(alpha: 0.1) : theme.colorScheme.errorContainer.withValues(alpha: 0.3),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(
          color: isOk ? Colors.green.withValues(alpha: 0.3) : theme.colorScheme.error.withValues(alpha: 0.3),
        ),
      ),
      child: Row(
        children: [
          Icon(
            isOk ? Icons.check_circle : Icons.error_outline,
            color: isOk ? Colors.green : theme.colorScheme.error,
            size: 20,
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  isOk ? 'Sucesso' : 'Falha',
                  style: theme.textTheme.labelLarge?.copyWith(
                    color: isOk ? Colors.green : theme.colorScheme.error,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                Text(
                  log.message.length > 80 ? '${log.message.substring(0, 80)}…' : log.message,
                  style: theme.textTheme.bodySmall,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                ),
              ],
            ),
          ),
          Text(
            _formatTime(log.localTime),
            style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant),
          ),
        ],
      ),
    );
  }

  String _formatTime(String iso) {
    try {
      final dt = DateTime.parse(iso);
      return '${dt.hour.toString().padLeft(2, '0')}:${dt.minute.toString().padLeft(2, '0')}';
    } catch (_) {
      return '';
    }
  }
}
