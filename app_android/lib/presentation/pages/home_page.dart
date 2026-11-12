// lib/presentation/pages/home_page.dart
// Tela principal — substitui a GUI do Python (CustomTkinter).

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/config.dart';
import '../../core/post_core.dart';
import '../../core/session.dart';
import '../../core/logger.dart';
import '../../core/scheduler_service.dart';
import '../../core/models.dart';
import '../widgets/status_card.dart';
import '../widgets/action_button.dart';
import 'config_page.dart';
import 'schedule_page.dart';
import 'agenda_page.dart';
import 'logs_page.dart';

class HomePage extends StatefulWidget {
  const HomePage({super.key});

  @override
  State<HomePage> createState() => _HomePageState();
}

class _HomePageState extends State<HomePage> {
  final ConfigService _configService = ConfigService.instance;
  final Logger _logger = Logger.instance;

  bool _isLoading = true;
  bool _isConfigured = false;
  ConfigData? _config;
  LogEntry? _lastLog;
  String? _statusMessage;
  bool _isSending = false;

  @override
  void initState() {
    super.initState();
    _loadInitialData();
  }

  Future<void> _loadInitialData() async {
    final config = await _configService.load();
    final logs = await _logger.read(limit: 1);

    setState(() {
      _config = config;
      _isConfigured = config.isValidForExecution;
      _lastLog = logs.isNotEmpty ? logs.first : null;
      _isLoading = false;
    });
  }

  Future<void> _executeImmediate() async {
    if (!_isConfigured || _config == null) {
      _showSnack('Configure CPF, SENHA e URL primeiro');
      return;
    }

    setState(() {
      _isSending = true;
      _statusMessage = 'Obtendo captcha…';
    });

    final cookieJar = CookieJar();
    final client = createBrowserClient(baseUrl: _config!.targetUrl, cookieJar: cookieJar);

    try {
      final result = await executarPost(
        config: _config!,
        client: client,
        onProgress: (stage) {
          if (mounted) {
            setState(() {
              _statusMessage = stage == 'captcha'
                  ? 'Obtendo captcha…'
                  : stage == 'login'
                      ? 'Enviando login…'
                      : 'Avaliando resultado…';
            });
          }
        },
      );

      // Log local
      await _logger.log(LogEntry(
        timestampUtc: DateTime.now().toUtc().toIso8601String(),
        localTime: DateTime.now().toIso8601String(),
        status: result.ok ? 'ok' : 'falha',
        outcome: result.ok ? 'success' : 'failure',
        message: result.body,
        attempts: '1',
        webhookOk: 'false',
      ));

      // Webhook se configurado
      if (_config!.webhookUrl.isNotEmpty) {
        setState(() => _statusMessage = 'Enviando webhook…');
        final webhookOk = await _sendWebhook(_config!, result);
        await _logger.log(LogEntry(
          timestampUtc: DateTime.now().toUtc().toIso8601String(),
          localTime: DateTime.now().toIso8601String(),
          status: 'webhook',
          outcome: webhookOk ? 'success' : 'failure',
          message: webhookOk ? 'Webhook entregue' : 'Falha no webhook',
          attempts: '1',
          webhookOk: webhookOk.toString(),
        ));
      }

      if (mounted) {
        setState(() {
          _statusMessage = result.ok ? '✅ Batimento realizado com sucesso' : '❌ Falha no batimento';
          _lastLog = LogEntry(
            timestampUtc: DateTime.now().toUtc().toIso8601String(),
            localTime: DateTime.now().toIso8601String(),
            status: result.ok ? 'ok' : 'falha',
            outcome: result.ok ? 'success' : 'failure',
            message: result.body,
            attempts: '1',
            webhookOk: 'false',
          );
        });
        _showSnack(result.ok ? 'Sucesso!' : 'Falha: ${result.body}');
      }
    } catch (e) {
      if (mounted) {
        setState(() => _statusMessage = '❌ Erro: $e');
        _showSnack('Erro: $e');
      }
    } finally {
      client.close();
      if (mounted) setState(() => _isSending = false);
    }
  }

  Future<bool> _sendWebhook(ConfigData config, ApiResult result) async {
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
            {'title': 'Operação', 'value': 'manual'},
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
        Uri.parse(config.webhookUrl),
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

  void _showSnack(String msg) {
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg)));
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    if (_isLoading) {
      return const Scaffold(body: Center(child: CircularProgressIndicator()));
    }

    return Scaffold(
      appBar: AppBar(
        title: const Text('Nexus | Ponto Digital'),
        actions: [
          IconButton(
            icon: const Icon(Icons.settings),
            onPressed: () => Navigator.push(
              context,
              MaterialPageRoute(builder: (_) => const ConfigPage()),
            ).then((_) => _loadInitialData()),
            tooltip: 'Configurações',
          ),
        ],
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // Status card
            StatusCard(
              title: 'Status do Sistema',
              configured: _isConfigured,
              lastLog: _lastLog,
              onConfigTap: () => Navigator.push(
                context,
                MaterialPageRoute(builder: (_) => const ConfigPage()),
              ).then((_) => _loadInitialData()),
            ),
            const SizedBox(height: 16),

            // Quick actions
            Text('Ações Rápidas', style: theme.textTheme.titleMedium),
            const SizedBox(height: 8),
            Wrap(
              spacing: 12,
              runSpacing: 12,
              children: [
                ActionButton(
                  icon: Icons.play_arrow,
                  label: 'Bater Ponto Agora',
                  onPressed: _isSending ? null : _executeImmediate,
                  isLoading: _isSending,
                  color: theme.colorScheme.primary,
                ),
                ActionButton(
                  icon: Icons.schedule,
                  label: 'Agendar (minutos)',
                  onPressed: () => Navigator.push(
                    context,
                    MaterialPageRoute(builder: (_) => const SchedulePage()),
                  ),
                ),
                ActionButton(
                  icon: Icons.calendar_today,
                  label: 'Agenda (dia/hora)',
                  onPressed: () => Navigator.push(
                    context,
                    MaterialPageRoute(builder: (_) => const AgendaPage()),
                  ),
                ),
                ActionButton(
                  icon: Icons.history,
                  label: 'Ver Logs',
                  onPressed: () => Navigator.push(
                    context,
                    MaterialPageRoute(builder: (_) => const LogsPage()),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 24),

            // Status message
            if (_statusMessage != null)
              Card(
                color: _statusMessage!.startsWith('✅')
                    ? theme.colorScheme.primaryContainer
                    : _statusMessage!.startsWith('❌')
                        ? theme.colorScheme.errorContainer
                        : theme.colorScheme.surfaceContainerHighest,
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Text(
                    _statusMessage!,
                    style: theme.textTheme.bodyMedium,
                    textAlign: TextAlign.center,
                  ),
                ),
              ),

            const SizedBox(height: 24),

            // Info
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Informações', style: theme.textTheme.titleMedium),
                    const SizedBox(height: 8),
                    _InfoRow(label: 'Versão', value: '0.2.0-beta (Flutter)'),
                    _InfoRow(label: 'Modo', value: _isConfigured ? 'Configurado ✓' : 'Não configurado ⚠'),
                    if (_config != null) ...[
                      _InfoRow(label: 'URL Alvo', value: _config!.targetUrl),
                      _InfoRow(label: 'CPF', value: _maskCpf(_config!.cpf)),
                      _InfoRow(label: 'Webhook', value: _config!.webhookUrl.isNotEmpty ? 'Configurado' : 'Não configurado'),
                    ],
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

import 'package:http/http.dart' as http;
import 'dart:convert';

class _InfoRow extends StatelessWidget {
  const _InfoRow({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 100,
            child: Text(label, style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant)),
          ),
          Expanded(child: Text(value, style: theme.textTheme.bodyMedium)),
        ],
      ),
    );
  }
}

import 'package:http/http.dart' as http;
import 'dart:convert';
