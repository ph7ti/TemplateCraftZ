// lib/main.dart
// Ponto de entrada mínimo: sem serviços de background.
// A tela inicial é a única coisa que carrega no boot, para isolar falhas.

import 'package:flutter/material.dart';

import 'presentation/pages/dashboard_page.dart';

void main() {
  runApp(const NexusApp());
}

class NexusApp extends StatelessWidget {
  const NexusApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Nexus | Ponto Digital',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorSchemeSeed: const Color(0xFF2563EB),
        useMaterial3: true,
        brightness: Brightness.dark,
      ),
      home: const DashboardPage(),
    );
  }
}
