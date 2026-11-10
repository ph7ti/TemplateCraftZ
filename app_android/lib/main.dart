import 'package:flutter/material.dart';

import 'services/api_client.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final api = ApiClient(baseUrl: const String.fromEnvironment('API_BASE_URL'));
  runApp(App(api: api));
}

class App extends StatelessWidget {
  const App({super.key, required this.api});

  final ApiClient api;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'App Android',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorSchemeSeed: const Color(0xFF2563EB),
        useMaterial3: true,
      ),
      darkTheme: ThemeData(
        colorSchemeSeed: const Color(0xFF2563EB),
        brightness: Brightness.dark,
        useMaterial3: true,
      ),
      home: HomePage(api: api),
    );
  }
}

class HomePage extends StatefulWidget {
  const HomePage({super.key, required this.api});

  final ApiClient api;

  @override
  State<HomePage> createState() => _HomePageState();
}

class _HomePageState extends State<HomePage> {
  late Future<ApiResult> _result;

  @override
  void initState() {
    super.initState();
    _result = widget.api.ping();
  }

  void _reload() {
    setState(() {
      _result = widget.api.ping();
    });
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(title: const Text('App Android')),
      body: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Migração da web para Flutter',
              style: theme.textTheme.headlineSmall,
            ),
            const SizedBox(height: 8),
            Text(
              'Esta tela é o ponto de partida para portar cada página da sua '
              'aplicação web em Python para widgets Flutter.',
              style: theme.textTheme.bodyMedium,
            ),
            const SizedBox(height: 24),
            FutureBuilder<ApiResult>(
              future: _result,
              builder: (context, snapshot) {
                if (snapshot.connectionState != ConnectionState.done) {
                  return const Padding(
                    padding: EdgeInsets.symmetric(vertical: 16),
                    child: LinearProgressIndicator(),
                  );
                }
                final result = snapshot.data;
                final failed = snapshot.hasError || (result?.ok == false);
                final message = snapshot.hasError
                    ? '${snapshot.error}'
                    : (result?.body ?? 'Sem resposta da API.');
                return Card(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Icon(
                          failed ? Icons.error_outline : Icons.check_circle,
                          color: failed ? theme.colorScheme.error : Colors.green,
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: Text(
                            message,
                            style: theme.textTheme.bodySmall,
                          ),
                        ),
                      ],
                    ),
                  ),
                );
              },
            ),
            const Spacer(),
            SizedBox(
              width: double.infinity,
              child: FilledButton.icon(
                onPressed: _reload,
                icon: const Icon(Icons.refresh),
                label: const Text('Testar API outra vez'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
