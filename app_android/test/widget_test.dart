import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'package:app_android/core/models.dart';
import 'package:app_android/core/store.dart';
import 'package:app_android/main.dart';
import 'package:app_android/presentation/pages/dashboard_page.dart';

void main() {
  setUp(() {
    AppStore.instance.clientFactory = http.Client.new;
  });

  testWidgets('painel mostra as três seções do app web', (tester) async {
    await tester.pumpWidget(
      const MaterialApp(home: DashboardPage(enableTicker: false)),
    );
    await tester.pump(const Duration(milliseconds: 200));

    expect(find.text('Nexus | Ponto Digital'), findsOneWidget);
    expect(find.text('Ações'), findsOneWidget);
    expect(find.text('Agendamentos (dia e horário)'), findsOneWidget);
    expect(find.text('Últimos registros'), findsOneWidget);
  });

  testWidgets('app inicia direto no painel', (tester) async {
    await tester.pumpWidget(const NexusApp());
    await tester.pump(const Duration(milliseconds: 200));

    expect(find.text('Nexus | Ponto Digital'), findsOneWidget);
    expect(find.text('Enviar agora'), findsOneWidget);
    expect(find.text('Dry-run'), findsOneWidget);
    expect(find.text('Atualizar logs'), findsOneWidget);

    // Descarta a árvore para cancelar o ticker periódico.
    await tester.pumpWidget(const SizedBox.shrink());
  });

  testWidgets('validação de minutos inválidos', (tester) async {
    await tester.pumpWidget(
      const MaterialApp(home: DashboardPage(enableTicker: false)),
    );
    await tester.pump(const Duration(milliseconds: 200));

    await tester.enterText(find.byType(TextField).first, '0');
    await tester.tap(find.text('Agendar').first);
    await tester.pump(const Duration(milliseconds: 300));

    expect(find.textContaining('maior que zero'), findsWidgets);
  });

  testWidgets('envio com resposta ok atualiza a tabela de registros', (tester) async {
    await tester.runAsync(() async {
      await AppStore.instance.saveConfig(const ConfigData(
        cpf: '12345678901',
        senha: 'segredo',
        targetUrl: 'https://ponto.exemplo.com',
      ));
      AppStore.instance.clientFactory = () => MockClient((request) async {
            if (request.method == 'GET') return http.Response('', 200);
            return http.Response('registrado com sucesso', 200);
          });
    });

    await tester.pumpWidget(
      const MaterialApp(home: DashboardPage(enableTicker: false)),
    );
    await tester.pump(const Duration(milliseconds: 50));

    await tester.tap(find.text('Enviar agora'));
    // Deixa o I/O real (arquivos) concluir fora do relógio simulado.
    await tester.runAsync(
      () => Future<void>.delayed(const Duration(milliseconds: 500)),
    );
    await tester.pump();

    expect(find.text('200'), findsWidgets);
  });
}
