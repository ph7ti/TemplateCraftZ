// lib/core/config.dart
// Configuração segura usando FlutterSecureStorage (substitui Fernet do Python).
// Sem cofre/token no dispositivo — apenas armazenamento criptografado local.

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'models.dart';

class ConfigService {
  ConfigService._();
  static final ConfigService instance = ConfigService._();

  static const _storage = FlutterSecureStorage(
    aOptions: AndroidOptions(
      encryptedSharedPreferences: true,
      keyCipherAlgorithm: KeyCipherAlgorithm.AES_GCM_NO_PADDING,
      storageCipherAlgorithm: StorageCipherAlgorithm.AES_GCM_NO_PADDING,
    ),
    iOptions: IOSOptions(
      accessibility: KeychainAccessibility.first_unlock_this_device,
    ),
  );

  // Chaves no secure storage
  static const _kCpf = 'config_cpf';
  static const _kSenha = 'config_senha';
  static const _kTargetUrl = 'config_target_url';
  static const _kWebhookUrl = 'config_webhook_url';
  static const _kSuccessMarkers = 'config_success_markers';
  static const _kErrorMarkers = 'config_error_markers';
  static const _kCaptchaPath = 'config_captcha_path';
  static const _kLoginPath = 'config_login_path';
  static const _kLocalCode = 'config_local_code';
  static const _kFieldCode = 'config_field_code';
  static const _kActionCode = 'config_action_code';
  static const _kSchedule = 'config_schedule';
  static const _kHolidays = 'config_holidays';

  // Chaves no SharedPreferences (não sensíveis, para acesso rápido)
  static const _kPrefsPrefix = 'config_';

  /// Carrega configuração completa (secure + prefs).
  Future<ConfigData> load() async {
    final prefs = await SharedPreferences.getInstance();
    final secure = <String, String>{};

    // Lê do secure storage (valores sensíveis)
    for (final key in [_kCpf, _kSenha, _kTargetUrl, _kWebhookUrl]) {
      final value = await _storage.read(key: key);
      if (value != null && value.isNotEmpty) {
        secure[key] = value;
      }
    }

    // Lê do SharedPreferences (valores não sensíveis + cache)
    final prefsMap = <String, String>{};
    for (final key in [
      _kSuccessMarkers,
      _kErrorMarkers,
      _kCaptchaPath,
      _kLoginPath,
      _kLocalCode,
      _kFieldCode,
      _kActionCode,
      _kSchedule,
      _kHolidays,
    ]) {
      final value = prefs.getString('$_kPrefsPrefix$key');
      if (value != null && value.isNotEmpty) {
        prefsMap[key] = value;
      }
    }

    // Merge: secure storage tem prioridade para campos que existem lá
    final map = <String, String>{};
    map.addAll(prefsMap);
    if (secure.containsKey(_kCpf)) map['CPF'] = secure[_kCpf]!;
    if (secure.containsKey(_kSenha)) map['SENHA'] = secure[_kSenha]!;
    if (secure.containsKey(_kTargetUrl)) map['TARGET_URL'] = secure[_kTargetUrl]!;
    if (secure.containsKey(_kWebhookUrl)) map['WEBHOOK_URL'] = secure[_kWebhookUrl]!;

    // Fallback para defaults nos campos opcionais
    map.putIfAbsent('CAPTCHA_PATH', () => '/captcha.asp');
    map.putIfAbsent('LOGIN_PATH', () => '/default.asp');
    map.putIfAbsent('LOCAL_CODE', () => '5469');
    map.putIfAbsent('FIELD_CODE', () => '2');
    map.putIfAbsent('ACTION_CODE', () => '1');

    return ConfigData.fromMap(map);
  }

  /// Salva configuração (sensível no secure storage, resto no prefs).
  Future<void> save(ConfigData config) async {
    final prefs = await SharedPreferences.getInstance();

    // Secure storage
    await _storage.write(key: _kCpf, value: config.cpf);
    await _storage.write(key: _kSenha, value: config.senha);
    await _storage.write(key: _kTargetUrl, value: config.targetUrl);
    await _storage.write(key: _kWebhookUrl, value: config.webhookUrl);

    // SharedPreferences
    await prefs.setString('$_kPrefsPrefix$_kSuccessMarkers', config.successMarkers.join(','));
    await prefs.setString('$_kPrefsPrefix$_kErrorMarkers', config.errorMarkers.join(','));
    await prefs.setString('$_kPrefsPrefix$_kCaptchaPath', config.captchaPath);
    await prefs.setString('$_kPrefsPrefix$_kLoginPath', config.loginPath);
    await prefs.setString('$_kPrefsPrefix$_kLocalCode', config.localCode);
    await prefs.setString('$_kPrefsPrefix$_kFieldCode', config.fieldCode);
    await prefs.setString('$_kPrefsPrefix$_kActionCode', config.actionCode);
    await prefs.setString('$_kPrefsPrefix$_kSchedule', config.schedule);
    await prefs.setString('$_kPrefsPrefix$_kHolidays', config.holidays);
  }

  /// Limpa toda a configuração (logout/reset).
  Future<void> clear() async {
    await _storage.deleteAll();
    final prefs = await SharedPreferences.getInstance();
    final keys = prefs.getKeys().where((k) => k.startsWith(_kPrefsPrefix)).toList();
    for (final k in keys) {
      await prefs.remove(k);
    }
  }

  /// Verifica se há configuração mínima para execução.
  Future<bool> get isConfigured async {
    final config = await load();
    return config.isValidForExecution;
  }

  /// Atualiza apenas um campo (útil para UI).
  Future<void> updateField(String field, String value) async {
    final config = await load();
    ConfigData updated;
    switch (field) {
      case 'CPF':
        updated = config.copyWith(cpf: value);
        break;
      case 'SENHA':
        updated = config.copyWith(senha: value);
        break;
      case 'TARGET_URL':
        updated = config.copyWith(targetUrl: value);
        break;
      case 'WEBHOOK_URL':
        updated = config.copyWith(webhookUrl: value);
        break;
      case 'SUCCESS_MARKERS':
        updated = config.copyWith(successMarkers: parseMarkers(value));
        break;
      case 'ERROR_MARKERS':
        updated = config.copyWith(errorMarkers: parseMarkers(value));
        break;
      case 'CAPTCHA_PATH':
        updated = config.copyWith(captchaPath: value);
        break;
      case 'LOGIN_PATH':
        updated = config.copyWith(loginPath: value);
        break;
      case 'LOCAL_CODE':
        updated = config.copyWith(localCode: value);
        break;
      case 'FIELD_CODE':
        updated = config.copyWith(fieldCode: value);
        break;
      case 'ACTION_CODE':
        updated = config.copyWith(actionCode: value);
        break;
      case 'SCHEDULE':
        updated = config.copyWith(schedule: value);
        break;
      case 'HOLIDAYS':
        updated = config.copyWith(holidays: value);
        break;
      default:
        throw ArgumentError('Campo desconhecido: $field');
    }
    await save(updated);
  }
}
