import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

import 'core/config/app_config.dart';
import 'core/theme/app_theme.dart';
import 'ui/router/app_router.dart';
import 'ui/state/app_state.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();

  if (AppConfig.hasSupabaseConfig) {
    await Supabase.initialize(
      url: AppConfig.supabaseUrl,
      publishableKey: AppConfig.supabasePublishableKey,
    );
  }

  final appState = AppState();
  if (appState.isSignedIn) {
    await appState.bootstrap();
  }

  runApp(FandLApp(appState: appState));
}

class FandLApp extends StatefulWidget {
  const FandLApp({super.key, required this.appState});

  final AppState appState;

  @override
  State<FandLApp> createState() => _FandLAppState();
}

class _FandLAppState extends State<FandLApp> {
  late final _router = createAppRouter(widget.appState);

  @override
  Widget build(BuildContext context) {
    return ChangeNotifierProvider.value(
      value: widget.appState,
      child: Consumer<AppState>(
        builder: (context, state, _) {
          return MaterialApp.router(
            title: 'F&L',
            debugShowCheckedModeBanner: false,
            scrollBehavior: const _NoScrollbarBehavior(),
            theme: AppTheme.light(),
            darkTheme: AppTheme.dark(),
            themeMode: state.themeMode,
            routerConfig: _router,
          );
        },
      ),
    );
  }
}

class _NoScrollbarBehavior extends MaterialScrollBehavior {
  const _NoScrollbarBehavior();

  @override
  Widget buildScrollbar(
    BuildContext context,
    Widget child,
    ScrollableDetails details,
  ) => child;
}
