// lib/main.dart
// Ponto de entrada do app Flutter — configuração, rotas, providers e inicialização de serviços.

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:workmanager/workmanager.dart';

import 'core/config.dart';
import 'core/scheduler_service.dart';
import 'core/logger.dart';
import 'presentation/pages/home_page.dart';
import 'presentation/pages/config_page.dart';
import 'presentation/pages/schedule_page.dart';
import 'presentation/pages/agenda_page.dart';
import 'presentation/pages/logs_page.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();

  // Inicializa logger (cria diretório de logs)
  await Logger.instance.init();

  // Inicializa WorkManager para agendamento em background
  await initializeSchedulerService();

  runApp(const NexusApp());
}

class NexusApp extends StatelessWidget {
  const NexusApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MultiProvider(
      providers: [
        // ConfigService como singleton
        Provider<ConfigService>.value(value: ConfigService.instance),
        // Logger como singleton
        Provider<Logger>.value(value: Logger.instance),
      ],
      child: MaterialApp(
        title: 'Nexus | Ponto Digital',
        debugShowCheckedModeBanner: false,
        theme: ThemeData(
          colorSchemeSeed: const Color(0xFF2563EB), // Blue 600
          useMaterial3: true,
          brightness: Brightness.light,
        ),
        darkTheme: ThemeData(
          colorSchemeSeed: const Color(0xFF2563EB),
          useMaterial3: true,
          brightness: Brightness.dark,
        ),
        themeMode: ThemeMode.system,
        initialRoute: '/',
        routes: {
          '/': (context) => const HomePage(),
          '/config': (context) => const ConfigPage(),
          '/schedule': (context) => const SchedulePage(),
          '/agenda': (context) => const AgendaPage(),
          '/logs': (context) => const LogsPage(),
        },
        onGenerateRoute: (settings) {
          // Rotas com argumentos se necessário no futuro
          return null;
        },
      ),
    );
  }
}
