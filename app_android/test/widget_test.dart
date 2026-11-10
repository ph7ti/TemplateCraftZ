import 'package:flutter_test/flutter_test.dart';

import 'package:app_android/main.dart';
import 'package:app_android/services/api_client.dart';

void main() {
  testWidgets('tela inicial mostra o título e o aviso de API', (tester) async {
    await tester.pumpWidget(App(api: ApiClient(baseUrl: '')));
    await tester.pumpAndSettle();

    expect(find.text('App Android'), findsOneWidget);
    expect(
      find.textContaining('API_BASE_URL'),
      findsOneWidget,
    );
  });
}
