// lib/presentation/pages/config_page.dart
// Tela de configuração — substitui a janela "Configurar Variáveis" do Python.

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/config.dart';
import '../../core/models.dart';
import '../widgets/action_button.dart';

class ConfigPage extends StatefulWidget {
  const ConfigPage({super.key});

  @override
  State<ConfigPage> createState() => _ConfigPageState();
}

class _ConfigPageState extends State<ConfigPage> {
  final ConfigService _configService = ConfigService.instance;
  final _formKey = GlobalKey<FormState>();

  late TextEditingController _cpfController;
  late TextEditingController _senhaController;
  late TextEditingController _targetUrlController;
  late TextEditingController _webhookUrlController;
  late TextEditingController _successMarkersController;
  late TextEditingController _errorMarkersController;
  late TextEditingController _captchaPathController;
  late TextEditingController _loginPathController;
  late TextEditingController _localCodeController;
  late TextEditingController _fieldCodeController;
  late TextEditingController _actionCodeController;
  late TextEditingController _scheduleController;
  late TextEditingController _holidaysController;

  bool _isLoading = true;
  bool _isSaving = false;
  bool _obscureSenha = true;

  @override
  void initState() {
    super.initState();
    _initControllers();
    _loadConfig();
  }

  void _initControllers() {
    _cpfController = TextEditingController();
    _senhaController = TextEditingController();
    _targetUrlController = TextEditingController();
    _webhookUrlController = TextEditingController();
    _successMarkersController = TextEditingController();
    _errorMarkersController = TextEditingController();
    _captchaPathController = TextEditingController();
    _loginPathController = TextEditingController();
    _localCodeController = TextEditingController();
    _fieldCodeController = TextEditingController();
    _actionCodeController = TextEditingController();
    _scheduleController = TextEditingController();
    _holidaysController = TextEditingController();
  }

  Future<void> _loadConfig() async {
    final config = await _configService.load();
    if (!mounted) return;

    setState(() {
      _cpfController.text = config.cpf;
      _senhaController.text = config.senha;
      _targetUrlController.text = config.targetUrl;
      _webhookUrlController.text = config.webhookUrl;
      _successMarkersController.text = config.successMarkers.join(', ');
      _errorMarkersController.text = config.errorMarkers.join(', ');
      _captchaPathController.text = config.captchaPath;
      _loginPathController.text = config.loginPath;
      _localCodeController.text = config.localCode;
      _fieldCodeController.text = config.fieldCode;
      _actionCodeController.text = config.actionCode;
      _scheduleController.text = config.schedule;
      _holidaysController.text = config.holidays;
      _isLoading = false;
    });
  }

  Future<void> _saveConfig() async {
    if (!_formKey.currentState!.validate()) return;

    setState(() => _isSaving = true);

    try {
      final config = ConfigData(
        cpf: _cpfController.text.trim(),
        senha: _senhaController.text,
        targetUrl: _targetUrlController.text.trim(),
        webhookUrl: _webhookUrlController.text.trim(),
        successMarkers: parseMarkers(_successMarkersController.text),
        errorMarkers: parseMarkers(_errorMarkersController.text),
        captchaPath: _captchaPathController.text.trim(),
        loginPath: _loginPathController.text.trim(),
        localCode: _localCodeController.text.trim(),
        fieldCode: _fieldCodeController.text.trim(),
        actionCode: _actionCodeController.text.trim(),
        schedule: _scheduleController.text.trim(),
        holidays: _holidaysController.text.trim(),
      );

      await _configService.save(config);

      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Configuração salva com sucesso!')),
        );
        Navigator.pop(context);
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Erro ao salvar: $e')),
        );
      }
    } finally {
      if (mounted) setState(() => _isSaving = false);
    }
  }

  Future<void> _clearConfig() async {
    final confirm = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Limpar configuração?'),
        content: const Text('Isso removerá todas as credenciais e configurações salvas.'),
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
      await _configService.clear();
      if (mounted) {
        _cpfController.clear();
        _senhaController.clear();
        _targetUrlController.clear();
        _webhookUrlController.clear();
        _successMarkersController.clear();
        _errorMarkersController.clear();
        _captchaPathController.text = '/captcha.asp';
        _loginPathController.text = '/default.asp';
        _localCodeController.text = '5469';
        _fieldCodeController.text = '2';
        _actionCodeController.text = '1';
        _scheduleController.clear();
        _holidaysController.clear();
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Configuração limpa')),
        );
      }
    }
  }

  @override
  void dispose() {
    _cpfController.dispose();
    _senhaController.dispose();
    _targetUrlController.dispose();
    _webhookUrlController.dispose();
    _successMarkersController.dispose();
    _errorMarkersController.dispose();
    _captchaPathController.dispose();
    _loginPathController.dispose();
    _localCodeController.dispose();
    _fieldCodeController.dispose();
    _actionCodeController.dispose();
    _scheduleController.dispose();
    _holidaysController.dispose();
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
        title: const Text('Configurações'),
        actions: [
          TextButton.icon(
            onPressed: _clearConfig,
            icon: const Icon(Icons.delete_outline, size: 18),
            label: const Text('Limpar'),
            style: TextButton.styleFrom(foregroundColor: theme.colorScheme.error),
          ),
        ],
      ),
      body: Form(
        key: _formKey,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            // Obrigatórios
            _SectionHeader(title: 'Obrigatórios', icon: Icons.lock),
            _TextField(
              controller: _cpfController,
              label: 'CPF',
              hint: 'Apenas números',
              keyboardType: TextInputType.number,
              validator: (v) => v == null || v.trim().isEmpty ? 'Obrigatório' : null,
            ),
            _TextField(
              controller: _senhaController,
              label: 'Senha',
              obscureText: _obscureSenha,
              suffixIcon: IconButton(
                icon: Icon(_obscureSenha ? Icons.visibility : Icons.visibility_off),
                onPressed: () => setState(() => _obscureSenha = !_obscureSenha),
              ),
              validator: (v) => v == null || v.isEmpty ? 'Obrigatório' : null,
            ),
            _TextField(
              controller: _targetUrlController,
              label: 'URL do Sistema de Ponto',
              hint: 'https://ponto.exemplo.com',
              keyboardType: TextInputType.url,
              validator: (v) => v == null || v.trim().isEmpty ? 'Obrigatório' : null,
            ),

            const SizedBox(height: 24),

            // Opcionais
            _SectionHeader(title: 'Opcionais', icon: Icons.tune),
            _TextField(
              controller: _webhookUrlController,
              label: 'Webhook URL (Teams/Power Automate)',
              hint: 'https://prod-xxx.logic.azure.com/...',
              keyboardType: TextInputType.url,
            ),
            _TextField(
              controller: _successMarkersController,
              label: 'Marcadores de Sucesso (separados por vírgula)',
              hint: 'sucesso, batido, confirmado',
            ),
            _TextField(
              controller: _errorMarkersController,
              label: 'Marcadores de Erro (separados por vírgula)',
              hint: 'erro, falha, inválido',
            ),

            const SizedBox(height: 24),

            // Avançados
            _SectionHeader(title: 'Avançados (geralmente não precisa alterar)', icon: Icons.build),
            _TextField(
              controller: _captchaPathController,
              label: 'Caminho do Captcha',
              initialValue: '/captcha.asp',
            ),
            _TextField(
              controller: _loginPathController,
              label: 'Caminho do Login',
              initialValue: '/default.asp',
            ),
            Row(
              children: [
                Expanded(child: _TextField(controller: _localCodeController, label: 'Código Local', initialValue: '5469')),
                const SizedBox(width: 12),
                Expanded(child: _TextField(controller: _fieldCodeController, label: 'Código Campo', initialValue: '2')),
              ],
            ),
            const SizedBox(height: 12),
            _TextField(
              controller: _actionCodeController,
              label: 'Código da Ação',
              initialValue: '1',
            ),

            const SizedBox(height: 24),

            // Agenda recorrente
            _SectionHeader(title: 'Agenda Recorrente Diária', icon: Icons.repeat),
            _TextField(
              controller: _scheduleController,
              label: 'Horários (HH:MM, separados por vírgula)',
              hint: '08:45,13:00,14:20,18:00',
            ),
            _TextField(
              controller: _holidaysController,
              label: 'Feriados (YYYY-MM-DD, separados por vírgula)',
              hint: '2026-01-01,2026-12-25',
            ),

            const SizedBox(height: 32),

            ActionButton(
              icon: Icons.save,
              label: _isSaving ? 'Salvando…' : 'Salvar Configuração',
              onPressed: _isSaving ? null : _saveConfig,
              isLoading: _isSaving,
              expanded: true,
            ),
          ],
        ),
      ),
    );
  }
}

class _SectionHeader extends StatelessWidget {
  const _SectionHeader({required this.title, required this.icon});

  final String title;
  final IconData icon;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Row(
        children: [
          Icon(icon, size: 20, color: theme.colorScheme.primary),
          const SizedBox(width: 8),
          Text(title, style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w600)),
        ],
      ),
    );
  }
}

class _TextField extends StatelessWidget {
  const _TextField({
    required this.controller,
    required this.label,
    this.hint,
    this.initialValue,
    this.obscureText = false,
    this.keyboardType,
    this.suffixIcon,
    this.validator,
  });

  final TextEditingController controller;
  final String label;
  final String? hint;
  final String? initialValue;
  final bool obscureText;
  final TextInputType? keyboardType;
  final Widget? suffixIcon;
  final String? Function(String?)? validator;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 16),
      child: TextFormField(
        controller: controller,
        decoration: InputDecoration(
          labelText: label,
          hintText: hint,
          suffixIcon: suffixIcon,
        ),
        obscureText: obscureText,
        keyboardType: keyboardType,
        initialValue: initialValue,
        validator: validator,
      ),
    );
  }
}
