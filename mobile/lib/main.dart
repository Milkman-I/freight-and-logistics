import 'package:material_ui/material_ui.dart';
import 'package:go_router/go_router.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

import 'config/app_config.dart';
import 'data/repositories/auth_repository.dart';
import 'data/repositories/finance_repository.dart';
import 'data/services/api_client.dart';
import 'ui/core/routing/app_router.dart';
import 'ui/core/theme/fl_theme.dart';
import 'ui/core/widgets/fl_page_loader.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();

  SupabaseClient? supabaseClient;
  if (AppConfig.supabasePublishableKey.isNotEmpty) {
    await Supabase.initialize(
      url: AppConfig.supabaseUrl,
      publishableKey: AppConfig.supabasePublishableKey,
    );
    supabaseClient = Supabase.instance.client;
  }

  runApp(FandlApp(supabaseClient: supabaseClient));
}

class FandlApp extends StatefulWidget {
  const FandlApp({super.key, this.supabaseClient, this.showBootLoader = true});

  final SupabaseClient? supabaseClient;
  final bool showBootLoader;

  @override
  State<FandlApp> createState() => _FandlAppState();
}

class _FandlAppState extends State<FandlApp> {
  late final AuthRepository _authRepository;
  late final FinanceRepository _financeRepository;
  late final GoRouter _router;

  ThemeMode _themeMode = ThemeMode.light;
  late bool _booting;

  @override
  void initState() {
    super.initState();
    _booting = widget.showBootLoader;
    _authRepository = AuthRepository(widget.supabaseClient);
    final apiClient = ApiClient(tokenProvider: _authRepository.getAccessToken);
    _financeRepository = FinanceRepository(apiClient: apiClient);
    _router = createAppRouter(
      authRepository: _authRepository,
      financeRepository: _financeRepository,
      isDarkMode: () => _themeMode == ThemeMode.dark,
      onToggleTheme: () {
        setState(() {
          _themeMode = _themeMode == ThemeMode.dark ? ThemeMode.light : ThemeMode.dark;
        });
      },
    );

    if (_booting) {
      Future<void>.delayed(const Duration(milliseconds: 650), () {
        if (mounted) setState(() => _booting = false);
      });
    }
  }

  @override
  void dispose() {
    _router.dispose();
    _authRepository.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp.router(
      debugShowCheckedModeBanner: false,
      title: 'F&L',
      theme: FlTheme.light(),
      darkTheme: FlTheme.dark(),
      themeMode: _themeMode,
      routerConfig: _router,
      builder: (context, child) {
        return Stack(
          children: [
            ?child,
            AnimatedSwitcher(
              duration: const Duration(milliseconds: 280),
              switchOutCurve: Curves.easeOut,
              child: _booting
                  ? const FlPageLoader(key: ValueKey('boot_loader'))
                  : const SizedBox.shrink(key: ValueKey('boot_done')),
            ),
          ],
        );
      },
    );
  }
}
