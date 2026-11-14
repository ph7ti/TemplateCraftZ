// lib/presentation/pages/config_page.dart
// Configuração simples baseada em arquivo local (sem plugins nativos).

import 'package:flutter/material.dart';

import '../../core/models.dart';
import '../../core/store.dart';
import '../../core/validation.dart';
import '../widgets/app_card.dart';

class ConfigPage extends StatefulWidget {
  const ConfigPage({super.key});

  @override
  State<ConfigPage> createState() => _ConfigPageState();
}

class _ConfigPageState extends State<ConfigPage> {
  final _cpf = TextEditingController();
  final _senha = TextEditingController();
  final _url = TextEditingController();
  final _webhook = TextEditingController();
  final _captcha = TextEditingController();
  final _login = TextEditingController();
  final _localCode = TextEditingController();
  final _fieldCode = TextEditingController();
  final _actionCode = TextEditingController();
  final _successMarkers = TextEditingController();
  final _errorMarkers = TextEditingController();
  final _schedule = TextEditingController();
  final _holidays = TextEditingController();

  bool _loading = true;
  bool _saving = false;
  bool _obscure = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    for (final c in [
      _cpf,
      _senha,
      _url,
      _webhook,
      _captcha,
      _login,
      _localCode,
      _fieldCode,
      _actionCode,
      _successMarkers,
      _errorMarkers,
      _schedule,
      _holidays,
    ]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _load() async {
    final config = await AppStore.instance.loadConfig();
    if (!mounted) return;
    setState(() {
      _cpf.text = config.cpf;
      _senha.text = config.senha;
      _url.text = config.targetUrl;
      _webhook.text = config.webhookUrl;
      _captcha.text = config.captchaPath;
      _login.text = config.loginPath;
      _localCode.text = config.localCode;
      _fieldCode.text = config.fieldCode;
      _actionCode.text = config.actionCode;
      _successMarkers.text = config.successMarkers.join(', ');
      _errorMarkers.text = config.errorMarkers.join(', ');
      _schedule.text = config.schedule;
      _holidays.text = config.holidays;
      _loading = false;
    });
  }

  Future<void> _save() async {
    setState(() => _saving = true);
    try {
      final config = ConfigData(
        cpf: _cpf.text.trim(),
        senha: _senha.text,
        targetUrl: _url.text.trim(),
        webhookUrl: _webhook.text.trim(),
        successMarkers: parseMarkers(_successMarkers.text),
        errorMarkers: parseMarkers(_errorMarkers.text),
        captchaPath: _captcha.text.trim().isEmpty ? '/captcha.asp' : _captcha.text.trim(),
        loginPath: _login.text.trim().isEmpty ? '/default.asp' : _login.text.trim(),
        localCode: _localCode.text.trim().isEmpty ? '5469' : _localCode.text.trim(),
        fieldCode: _fieldCode.text.trim().isEmpty ? '2' : _fieldCode.text.trim(),
        actionCode: _actionCode.text.trim().isEmpty ? '1' : _actionCode.text.trim(),
        schedule: _schedule.text.trim(),
        holidays: _holidays.text.trim(),
      );
      await AppStore.instance.saveConfig(config);
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Configuração salva.')),
      );
      Navigator.of(context).pop(true);
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Erro ao salvar: $error')),
      );
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) {
      return const Scaffold(body: Center(child: CircularProgressIndicator()));
    }

    return Scaffold(
      appBar: AppBar(title: const Text('Configuração')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          AppCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const SectionTitle('Credenciais'),
                const SizedBox(height: 12),
                _field(_cpf, 'CPF', keyboard: TextInputType.number),
                _field(
                  _senha,
                  'Senha',
                  obscure: _obscure,
                  suffix: IconButton(
                    icon: Icon(_obscure ? Icons.visibility : Icons.visibility_off),
                    onPressed: () => setState(() => _obscure = !_obscure),
                  ),
                ),
                _field(_url, 'URL do sistema de ponto',
                    keyboard: TextInputType.url,
                    hint: 'https://ponto.exemplo.com'),
                _field(_webhook, 'Webhook (opcional)',
                    keyboard: TextInputType.url),
              ],
            ),
          ),
          const SizedBox(height: 16),
          AppCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const SectionTitle('Protocolo'),
                const SizedBox(height: 12),
                _field(_captcha, 'Caminho do captcha', hint: '/captcha.asp'),
                _field(_login, 'Caminho do login', hint: '/default.asp'),
                _field(_localCode, 'Código do local', hint: '5469'),
                _field(_fieldCode, 'Código do campo', hint: '2'),
                _field(_actionCode, 'Código da ação', hint: '1'),
              ],
            ),
          ),
          const SizedBox(height: 16),
          AppCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const SectionTitle('Confirmação do registro'),
                const SizedBox(height: 8),
                Text(
                  'O sistema de ponto responde 200 mesmo quando não registra. '
                  'Informe um trecho que só aparece na resposta de sucesso '
                  '(por exemplo: "Registro efetuado").',
                  style: Theme.of(context).textTheme.bodySmall?.copyWith(
                        color: Theme.of(context).colorScheme.onSurfaceVariant,
                      ),
                ),
                const SizedBox(height: 12),
                _field(
                  _successMarkers,
                  'Marcadores de sucesso',
                  hint: 'Registro efetuado, sucesso',
                ),
                _field(
                  _errorMarkers,
                  'Marcadores de erro',
                  hint: 'inválido, já registrado',
                ),
              ],
            ),
          ),
          const SizedBox(height: 16),
          AppCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const SectionTitle('Agenda recorrente'),
                const SizedBox(height: 12),
                _field(_schedule, 'Horários', hint: '08:45,13:00,14:20,18:00'),
                _field(_holidays, 'Feriados', hint: '2026-01-01,2026-12-25'),
              ],
            ),
          ),
          const SizedBox(height: 24),
          FilledButton(
            onPressed: _saving ? null : _save,
            style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(52)),
            child: _saving
                ? const SizedBox(
                    height: 20,
                    width: 20,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : const Text('Salvar'),
          ),
        ],
      ),
    );
  }

  Widget _field(
    TextEditingController controller,
    String label, {
    String? hint,
    bool obscure = false,
    TextInputType? keyboard,
    Widget? suffix,
  }) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: TextField(
        controller: controller,
        obscureText: obscure,
        keyboardType: keyboard,
        decoration: InputDecoration(
          labelText: label,
          hintText: hint,
          border: const OutlineInputBorder(),
          isDense: true,
          suffixIcon: suffix,
        ),
      ),
    );
  }
}
