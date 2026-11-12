import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:app_android/main.dart';
import 'package:app_android/presentation/pages/dashboard_page.dart';

void main() {
  testWidgets('painel mostra as três seções do app web', (tester) async {
    await tester.pumpWidget(const NexusApp());
    await tester.pump(const Duration(milliseconds: 200));

    expect(find.text('Nexus | Ponto Digital'), findsOneWidget);
    expect(find.text('Ações'), findsOneWidget);
    expect(find.text('Agendamentos (dia e horário)'), findsOneWidget);
    expect(find.text('Últimos registros'), findsOneWidget);
  });

  testWidgets('painel mostra os botões principais', (tester) async {
    await tester.pumpWidget(const MaterialApp(home: DashboardPage()));
    await tester.pump(const Duration(milliseconds: 200));

    expect(find.text('Enviar agora'), findsOneWidget);
    expect(find.text('Dry-run'), findsOneWidget);
    expect(find.text('Atualizar logs'), findsOneWidget);
    expect(find.text('Nenhum agendamento pendente.'), findsOneWidget);
  });

  testWidgets('dry-run sem configuração registra falha e informa', (tester) async {
    await tester.pumpWidget(const MaterialApp(home: DashboardPage()));
    await tester.pump(const Duration(milliseconds: 200));

    await tester.tap(find.text('Dry-run'));
    await tester.pump(const Duration(milliseconds: 500));

    expect(find.textContaining('incompleta'), findsWidgets);
  });

  testWidgets('validação de minutos inválidos', (tester) async {
    await tester.pumpWidget(const MaterialApp(home: DashboardPage()));
    await tester.pump(const Duration(milliseconds: 200));

    await tester.enterText(find.byType(TextField).first, '0');
    await tester.tap(find.text('Agendar').first);
    await tester.pump(const Duration(milliseconds: 300));

    expect(find.textContaining('maior que zero'), findsWidgets);
  });
}
