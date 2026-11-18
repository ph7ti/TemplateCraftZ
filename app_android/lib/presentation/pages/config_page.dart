// lib/presentation/pages/config_page.dart
// Configuração: credenciais, confirmação, agenda, lembretes, headers e protocolo.

import 'dart:convert';
import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../core/alarms.dart';
import '../../core/config_backup.dart';
import '../../core/header_profile.dart';
import '../../core/models.dart';
import '../../core/reminders.dart';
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
  final _reminders = TextEditingController();
  final _headers = TextEditingController();

  bool _loading = true;
  bool _saving = false;
  bool _obscure = true;
  bool _remindersEnabled = false;
  Set<int> _scheduleDays = {1, 2, 3, 4, 5};
  Set<int> _reminderDays = {1, 2, 3, 4, 5};
  String? _headerInfo;
  String? _reminderInfo;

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
      _reminders,
      _headers,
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
      _reminders.text = config.reminders;
      _remindersEnabled = config.remindersEnabled;
      _scheduleDays = config.parsedScheduleDays;
      _reminderDays = config.parsedReminderDays;
      _headers.text = config.headerProfile;
      _loading = false;
      _refreshHeaderInfo();
    });
  }

  void _refreshHeaderInfo() {
    final profile = HeaderProfile.parse(_headers.text);
    _headerInfo = profile.isEmpty
        ? 'Nenhum header detectado.'
        : '${profile.length} headers (${profile.source})'
            '${profile.userAgent == null ? '' : ' · UA: ${profile.userAgent}'}';
  }

  String _daysToText(Set<int> days) {
    final ordered = days.toList()..sort();
    return ordered.join(',');
  }

  Future<void> _save() async {
    setState(() => _saving = true);
    try {
      final url = _url.text.trim();
      final config = ConfigData(
        cpf: _cpf.text.trim(),
        senha: _senha.text,
        targetUrl: url.isEmpty ? kDefaultTargetUrl : url,
        webhookUrl: _webhook.text.trim(),
        successMarkers: parseMarkers(_successMarkers.text),
        errorMarkers: parseMarkers(_errorMarkers.text),
        captchaPath: _captcha.text.trim().isEmpty ? '/captcha.asp' : _captcha.text.trim(),
        loginPath: _login.text.trim().isEmpty ? '/default.asp' : _login.text.trim(),
        localCode: _localCode.text.trim().isEmpty ? '5469' : _localCode.text.trim(),
        fieldCode: _fieldCode.text.trim().isEmpty ? '2' : _fieldCode.text.trim(),
        actionCode: _actionCode.text.trim().isEmpty ? '1' : _actionCode.text.trim(),
        schedule: _schedule.text.trim(),
        scheduleDays: _daysToText(_scheduleDays),
        holidays: _holidays.text.trim(),
        reminders: _reminders.text.trim(),
        reminderDays: _daysToText(_reminderDays),
        remindersEnabled: _remindersEnabled,
        headerProfile: _headers.text.trim(),
      );
      await AppStore.instance.saveConfig(config);

      // Reagenda o alarme do próximo batimento com a nova configuração.
      await reschedulePunchAlarm();

      if (config.remindersEnabled) {
        final granted = await ReminderService.instance.requestPermissions();
        final count = await ReminderService.instance.scheduleDaily(
          config.parsedReminderTimes,
          days: config.parsedReminderDays,
        );
        _reminderInfo = granted
            ? '$count lembrete(s) agendado(s).'
            : 'Permissão de notificação negada.';
      } else {
        await ReminderService.instance.cancelAll();
        _reminderInfo = 'Lembretes desativados.';
      }

      if (!mounted) return;
      setState(() {});
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Configuração salva. ${_reminderInfo ?? ''}')),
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

  Future<void> _testReminder() async {
    final ok = await ReminderService.instance.requestPermissions();
    await ReminderService.instance.showResult(
      'Notificação de teste. Tudo pronto para avisar na hora do ponto.',
    );
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(ok
            ? 'Notificação de teste enviada.'
            : 'Permissão negada. Ative as notificações nas configurações do Android.'),
      ),
    );
  }

  Future<void> _pasteHeaders() async {
    try {
      final data = await Clipboard.getData(Clipboard.kTextPlain);
      final text = data?.text ?? '';
      if (text.isEmpty) {
        _toast('Área de transferência vazia.');
        return;
      }
      setState(() {
        _headers.text = text;
        _refreshHeaderInfo();
      });
    } catch (error) {
      _toast('Não foi possível colar: $error');
    }
  }

  Future<void> _importHeaderFile() async {
    try {
      final files = await FilePicker.pickFiles(type: FileType.any);
      if (files == null || files.isEmpty) return;

      final file = files.first;
      final bytes = await file.readAsBytes();
      final content = utf8.decode(bytes, allowMalformed: true);

      setState(() {
        _headers.text = content;
        _refreshHeaderInfo();
      });
    } catch (error) {
      _toast('Falha ao importar arquivo: $error');
    }
  }

  void _toast(String message) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(message)),
    );
  }

  ConfigData _currentConfig() {
    final url = _url.text.trim();
    return ConfigData(
      cpf: _cpf.text.trim(),
      senha: _senha.text,
      targetUrl: url.isEmpty ? kDefaultTargetUrl : url,
      webhookUrl: _webhook.text.trim(),
      successMarkers: parseMarkers(_successMarkers.text),
      errorMarkers: parseMarkers(_errorMarkers.text),
      captchaPath: _captcha.text.trim().isEmpty ? '/captcha.asp' : _captcha.text.trim(),
      loginPath: _login.text.trim().isEmpty ? '/default.asp' : _login.text.trim(),
      localCode: _localCode.text.trim().isEmpty ? '5469' : _localCode.text.trim(),
      fieldCode: _fieldCode.text.trim().isEmpty ? '2' : _fieldCode.text.trim(),
      actionCode: _actionCode.text.trim().isEmpty ? '1' : _actionCode.text.trim(),
      schedule: _schedule.text.trim(),
      scheduleDays: _daysToText(_scheduleDays),
      holidays: _holidays.text.trim(),
      reminders: _reminders.text.trim(),
      reminderDays: _daysToText(_reminderDays),
      remindersEnabled: _remindersEnabled,
      headerProfile: _headers.text.trim(),
    );
  }

  /// Exporta as configurações para um arquivo escolhido pelo usuário.
  Future<void> _exportToFile() async {
    final json = ConfigBackup.encode(_currentConfig());
    try {
      final saved = await FilePicker.saveFile(
        dialogTitle: 'Salvar backup das configurações',
        fileName: ConfigBackup.suggestedFileName(),
        bytes: Uint8List.fromList(utf8.encode(json)),
      );
      if (saved != null) {
        _toast('Backup salvo.');
      }
    } catch (error) {
      // Sem gerenciador de arquivos: copia para a área de transferência.
      await Clipboard.setData(ClipboardData(text: json));
      _toast('Não foi possível salvar o arquivo. O JSON foi copiado.');
    }
  }

  /// Copia o JSON da configuração para a área de transferência.
  Future<void> _copyConfig() async {
    final json = ConfigBackup.encode(_currentConfig());
    await Clipboard.setData(ClipboardData(text: json));
    _toast('JSON copiado. Guarde em um lugar seguro.');
  }

  /// Importa um backup e preenche o formulário para revisão.
  Future<void> _importFromFile() async {
    try {
      final files = await FilePicker.pickFiles(type: FileType.any);
      if (files == null || files.isEmpty) return;

      final bytes = await files.first.readAsBytes();
      _applyBackup(utf8.decode(bytes, allowMalformed: true));
    } on ConfigBackupException catch (error) {
      _toast(error.message);
    } catch (error) {
      _toast('Falha ao importar: $error');
    }
  }

  /// Importa um backup colado da área de transferência.
  Future<void> _importFromClipboard() async {
    try {
      final data = await Clipboard.getData(Clipboard.kTextPlain);
      final text = data?.text ?? '';
      if (text.trim().isEmpty) {
        _toast('Área de transferência vazia.');
        return;
      }
      _applyBackup(text);
    } on ConfigBackupException catch (error) {
      _toast(error.message);
    } catch (error) {
      _toast('Falha ao importar: $error');
    }
  }

  void _applyBackup(String raw) {
    final config = ConfigBackup.decode(raw);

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
      _reminders.text = config.reminders;
      _remindersEnabled = config.remindersEnabled;
      _scheduleDays = config.parsedScheduleDays;
      _reminderDays = config.parsedReminderDays;
      _headers.text = config.headerProfile;
      _refreshHeaderInfo();
    });

    _toast('Backup carregado. Revise e toque em Salvar.');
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
                _field(
                  _url,
                  'URL do sistema de ponto',
                  keyboard: TextInputType.url,
                  hint: kDefaultTargetUrl,
                ),
                Text(
                  'Padrão: $kDefaultTargetUrl — altere apenas se necessário.',
                  style: Theme.of(context).textTheme.bodySmall?.copyWith(
                        color: Theme.of(context).colorScheme.onSurfaceVariant,
                      ),
                ),
                const SizedBox(height: 12),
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
                const SectionTitle('Confirmação do registro'),
                const SizedBox(height: 8),
                Text(
                  'O app já reconhece a marca "PontoRegistrado" e as mensagens '
                  'de erro do sistema. Use os campos abaixo apenas para '
                  'marcadores adicionais.',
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
                const SizedBox(height: 4),
                _weekdaySelector(
                  'Dias da agenda',
                  _scheduleDays,
                  (days) => setState(() => _scheduleDays = days),
                ),
                const SizedBox(height: 8),
                _field(_holidays, 'Feriados', hint: '2026-01-01,2026-12-25'),
              ],
            ),
          ),
          const SizedBox(height: 16),
          AppCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const SectionTitle('Lembretes'),
                const SizedBox(height: 8),
                Text(
                  'Nos horários abaixo o app avisa para bater o ponto, com as '
                  'opções bater agora, adiar 15 minutos, bater em outro '
                  'horário ou ignorar.',
                  style: Theme.of(context).textTheme.bodySmall?.copyWith(
                        color: Theme.of(context).colorScheme.onSurfaceVariant,
                      ),
                ),
                const SizedBox(height: 12),
                _field(_reminders, 'Horários dos lembretes',
                    hint: '08:40,12:55,17:50'),
                const SizedBox(height: 4),
                _weekdaySelector(
                  'Dias dos lembretes',
                  _reminderDays,
                  (days) => setState(() => _reminderDays = days),
                ),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Ativar lembretes'),
                  value: _remindersEnabled,
                  onChanged: (value) => setState(() => _remindersEnabled = value),
                ),
                OutlinedButton.icon(
                  onPressed: _testReminder,
                  icon: const Icon(Icons.notifications_active, size: 18),
                  label: const Text('Testar notificação'),
                ),
                if (_reminderInfo != null) ...[
                  const SizedBox(height: 8),
                  Text(_reminderInfo!,
                      style: Theme.of(context).textTheme.bodySmall),
                ],
              ],
            ),
          ),
          const SizedBox(height: 16),
          AppCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const SectionTitle('Headers do seu navegador'),
                const SizedBox(height: 8),
                Text(
                  'Cole aqui os headers de uma requisição real (botão direito '
                  'na requisição → Copiar → Copiar como cURL), ou importe um '
                  'arquivo .txt/.json. O app usa o User-Agent e os demais '
                  'headers da sua máquina para não parecer um robô.',
                  style: Theme.of(context).textTheme.bodySmall?.copyWith(
                        color: Theme.of(context).colorScheme.onSurfaceVariant,
                      ),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: _headers,
                  minLines: 4,
                  maxLines: 10,
                  style: const TextStyle(fontFamily: 'monospace', fontSize: 12),
                  onChanged: (_) => setState(_refreshHeaderInfo),
                  decoration: const InputDecoration(
                    hintText: "curl 'https://...' -H 'User-Agent: ...' -H 'Accept: ...'",
                    border: OutlineInputBorder(),
                    isDense: true,
                  ),
                ),
                const SizedBox(height: 8),
                if (_headerInfo != null)
                  Text(_headerInfo!,
                      style: Theme.of(context).textTheme.bodySmall),
                const SizedBox(height: 8),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    OutlinedButton.icon(
                      onPressed: _pasteHeaders,
                      icon: const Icon(Icons.content_paste, size: 18),
                      label: const Text('Colar'),
                    ),
                    OutlinedButton.icon(
                      onPressed: _importHeaderFile,
                      icon: const Icon(Icons.upload_file, size: 18),
                      label: const Text('Importar arquivo'),
                    ),
                    TextButton.icon(
                      onPressed: () => setState(() {
                        _headers.clear();
                        _refreshHeaderInfo();
                      }),
                      icon: const Icon(Icons.clear, size: 18),
                      label: const Text('Limpar'),
                    ),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: 16),
          AppCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const SectionTitle('Backup das configurações'),
                const SizedBox(height: 8),
                Text(
                  'Exporte para reinstalar o app sem configurar tudo de novo. '
                  'O arquivo inclui CPF, senha e URL — guarde com cuidado.',
                  style: Theme.of(context).textTheme.bodySmall?.copyWith(
                        color: Theme.of(context).colorScheme.onSurfaceVariant,
                      ),
                ),
                const SizedBox(height: 12),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    FilledButton.icon(
                      onPressed: _exportToFile,
                      icon: const Icon(Icons.save_alt, size: 18),
                      label: const Text('Exportar arquivo'),
                    ),
                    OutlinedButton.icon(
                      onPressed: _copyConfig,
                      icon: const Icon(Icons.copy_all, size: 18),
                      label: const Text('Copiar JSON'),
                    ),
                    OutlinedButton.icon(
                      onPressed: _importFromFile,
                      icon: const Icon(Icons.file_open, size: 18),
                      label: const Text('Importar arquivo'),
                    ),
                    OutlinedButton.icon(
                      onPressed: _importFromClipboard,
                      icon: const Icon(Icons.content_paste_go, size: 18),
                      label: const Text('Colar backup'),
                    ),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: 16),
          AppCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const SectionTitle('Protocolo'),
                const SizedBox(height: 8),
                Text(
                  'Ajustes técnicos do sistema de ponto. Só altere se souber '
                  'o que está fazendo.',
                  style: Theme.of(context).textTheme.bodySmall?.copyWith(
                        color: Theme.of(context).colorScheme.onSurfaceVariant,
                      ),
                ),
                const SizedBox(height: 12),
                _field(_captcha, 'Caminho do captcha', hint: '/captcha.asp'),
                _field(_login, 'Caminho do login', hint: '/default.asp'),
                _field(_localCode, 'Código do local', hint: '5469'),
                _field(_fieldCode, 'Código do campo', hint: '2'),
                _field(_actionCode, 'Código da ação', hint: '1'),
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

  /// Seletor de dias da semana (padrão: segunda a sexta).
  Widget _weekdaySelector(
    String label,
    Set<int> selected,
    ValueChanged<Set<int>> onChanged,
  ) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: Theme.of(context).textTheme.bodySmall?.copyWith(
                color: Theme.of(context).colorScheme.onSurfaceVariant,
              ),
        ),
        const SizedBox(height: 6),
        Wrap(
          spacing: 6,
          runSpacing: 6,
          children: [
            for (var day = 1; day <= 7; day++)
              FilterChip(
                label: Text(weekdayLabel(day)),
                selected: selected.contains(day),
                onSelected: (active) {
                  final updated = Set<int>.from(selected);
                  if (active) {
                    updated.add(day);
                  } else {
                    updated.remove(day);
                  }
                  if (updated.isEmpty) return; // pelo menos um dia
                  onChanged(updated);
                },
              ),
          ],
        ),
      ],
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
