import 'package:flutter_test/flutter_test.dart';

import 'package:app_android/main.dart';
import 'package:app_android/core/config.dart';
import 'package:app_android/core/models.dart';

void main() {
  testWidgets('tela inicial mostra o título e aviso de configuração', (tester) async {
    await tester.pumpWidget(const NexusApp());
    await tester.pumpAndSettle();

    expect(find.text('Nexus | Ponto Digital'), findsOneWidget);
    expect(
      find.textContaining('Configure CPF, SENHA e URL'),
      findsOneWidget,
    );
  });
}
