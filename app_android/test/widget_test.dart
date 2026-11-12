import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:app_android/presentation/pages/home_page.dart';
import 'package:app_android/presentation/widgets/status_card.dart';

void main() {
  testWidgets('StatusCard mostra aviso quando não configurado', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: StatusCard(
            title: 'Status do Sistema',
            configured: false,
            onConfigTap: () {},
          ),
        ),
      ),
    );
    await tester.pump();

    expect(find.text('Status do Sistema'), findsOneWidget);
    expect(
      find.textContaining('Configure CPF, SENHA e URL'),
      findsOneWidget,
    );
  });

  testWidgets('HomePage renderiza carregando', (tester) async {
    await tester.pumpWidget(
      const MaterialApp(home: HomePage()),
    );
    await tester.pump();

    expect(find.byType(CircularProgressIndicator), findsOneWidget);
  });
}
