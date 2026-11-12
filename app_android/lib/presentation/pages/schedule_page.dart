// lib/presentation/pages/schedule_page.dart
// Tela para agendamento one-shot em minutos (equivalente a --delay no CLI).

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/config.dart';
import '../../core/post_core.dart';
import '../../core/session.dart';
import '../../core/logger.dart';
import '../../core/models.dart';
import '../widgets/action_button.dart';

class SchedulePage extends StatefulWidget {
  const SchedulePage({super.key});

  @override
  State<SchedulePage> createState() => _SchedulePageState();
}

class _SchedulePageState extends State<SchedulePage> {
  final ConfigService _configService = ConfigService.instance;
  final Logger _logger = Logger.instance;

  final _formKey = GlobalKey<FormState>();
  final _minutesController = TextEditingController();
  bool _dryRun = false;
  bool _isLoading = true;
  bool _isConfigured = false;
  ConfigData? _config;
  String? _statusMessage;
  bool _isSending = false;

  @override
  void initState() {
    super.initState();
    _loadConfig();
  }

  Future<void> _loadConfig() async {
    final config = await _configService.load();
    if (!mounted) return;
    setState(() {
      _config = config;
      _isConfigured = config.isValidForExecution;
      _isLoading = false;
    });
  }

  Future<void> _executeScheduled() async {
    if (!_formKey.currentState!.validate()) return;
    if (!_isConfigured || _config == null) {
      _showSnack('Configure CPF, SENHA e URL primeiro');
      return;
    }

    final minutes = int.parse(_minutesController.text);
    final targetTime = DateTime.now().add(Duration(minutes: minutes));

    setState(() {
      _isSending = true;
      _statusMessage = _dryRun
          ? 'Dry-run agendado para ${_formatTime(targetTime)}…'
          : 'Agendado para ${_formatTime(targetTime)}…';
    });

    // Simula o agendamento: apenas espera e executa
    // Em produção, isso usaria workmanager ou alarm manager
    await Future.delayed(Duration(minutes: minutes));

    if (!mounted) return;

    if (_dryRun) {
      setState(() {
        _statusMessage = '✅ Dry-run concluído (nenhuma requisição enviada)';
        _isSending = false;
      });
      _showSnack('Dry-run: configuração válida, nenhuma requisição enviada');
      return;
    }

    setState(() => _statusMessage = 'Executando batimento agendado…');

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

      await _logger.log(LogEntry(
        timestampUtc: DateTime.now().toUtc().toIso8601String(),
        localTime: DateTime.now().toIso8601String(),
        status: result.ok ? 'ok' : 'falha',
        outcome: result.ok ? 'success' : 'failure',
        message: result.body,
        attempts: '1',
        webhookOk: 'false',
      ));

      if (_config!.webhookUrl.isNotEmpty) {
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
          _statusMessage = result.ok
              ? '✅ Batimento agendado realizado com sucesso'
              : '❌ Falha no batimento agendado';
          _isSending = false;
        });
        _showSnack(result.ok ? 'Sucesso!' : 'Falha: ${result.body}');
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _statusMessage = '❌ Erro: $e';
          _isSending = false;
        });
        _showSnack('Erro: $e');
      }
    } finally {
      client.close();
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
            {'title': 'Operação', 'value': 'agendado'},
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

  String _formatTime(DateTime dt) {
    return '${dt.hour.toString().padLeft(2, '0')}:${dt.minute.toString().padLeft(2, '0')}';
  }

  void _showSnack(String msg) {
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg)));
  }

  @override
  void dispose() {
    _minutesController.dispose();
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
        title: const Text('Agendar (minutos)'),
        leading: IconButton(
          icon: const Icon(Icons.arrow_back),
          onPressed: () => Navigator.pop(context),
        ),
      ),
      body: Padding(
        padding: const EdgeInsets.all(16),
        child: Form(
          key: _formKey,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('Agendamento Único', style: theme.textTheme.titleMedium),
                      const SizedBox(height: 8),
                      Text(
                        'Executa o batimento de ponto após o número de minutos informado. '
                        'Útil para testes ou situações pontuais.',
                        style: theme.textTheme.bodyMedium?.copyWith(color: theme.colorScheme.onSurfaceVariant),
                      ),
                      const SizedBox(height: 16),
                      TextFormField(
                        controller: _minutesController,
                        decoration: const InputDecoration(
                          labelText: 'Minutos até execução',
                          hintText: 'Ex.: 30',
                          suffixText: 'min',
                        ),
                        keyboardType: TextInputType.number,
                        validator: (v) {
                          if (v == null || v.trim().isEmpty) return 'Informe os minutos';
                          final n = int.tryParse(v);
                          if (n == null || n <= 0) return 'Deve ser um número positivo';
                          return null;
                        },
                      ),
                      const SizedBox(height: 12),
                      SwitchListTile(
                        title: const Text('Dry-run (simula, não envia)'),
                        subtitle: const Text('Mostra a configuração sem fazer requisição'),
                        value: _dryRun,
                        onChanged: (v) => setState(() => _dryRun = v),
                      ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 16),

              ActionButton(
                icon: _dryRun ? Icons.science : Icons.schedule_send,
                label: _dryRun ? 'Simular (Dry-run)' : 'Agendar Execução',
                onPressed: _isSending ? null : _executeScheduled,
                isLoading: _isSending,
                expanded: true,
              ),

              if (_statusMessage != null) ...[
                const SizedBox(height: 16),
                Card(
                  color: _statusMessage!.startsWith('✅')
                      ? theme.colorScheme.primaryContainer
                      : _statusMessage!.startsWith('❌')
                          ? theme.colorScheme.errorContainer
                          : theme.colorScheme.surfaceContainerHighest,
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Text(_statusMessage!, textAlign: TextAlign.center),
                  ),
                ),
              ],

              const Spacer(),

              if (!_isConfigured)
                Card(
                  color: theme.colorScheme.errorContainer,
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Row(
                      children: [
                        Icon(Icons.warning, color: theme.colorScheme.error),
                        const SizedBox(width: 12),
                        Expanded(
                          child: Text(
                            'Configure CPF, SENHA e URL nas Configurações antes de agendar.',
                            style: TextStyle(color: theme.colorScheme.onErrorContainer),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }
}

import 'package:http/http.dart' as http;
import 'dart:convert';
