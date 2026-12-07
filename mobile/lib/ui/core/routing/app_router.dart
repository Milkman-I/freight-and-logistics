import 'package:material_ui/material_ui.dart';
import 'package:go_router/go_router.dart';

import '../../../data/repositories/auth_repository.dart';
import '../../../data/repositories/finance_repository.dart';
import '../../features/activity/view_models/activity_view_model.dart';
import '../../features/activity/views/activity_view.dart';
import '../../features/auth/view_models/auth_view_model.dart';
import '../../features/auth/views/auth_view.dart';
import '../../features/dashboard/view_models/dashboard_view_model.dart';
import '../../features/dashboard/views/dashboard_view.dart';
import '../../features/kyc/view_models/kyc_view_model.dart';
import '../../features/kyc/views/kyc_view.dart';
import '../../features/send/view_models/send_view_model.dart';
import '../../features/send/views/send_view.dart';
import '../../features/welcome/views/welcome_view.dart';
import '../theme/fl_colors.dart';
import '../widgets/fl_animated_bottom_nav.dart';
import '../widgets/fl_logo.dart';

GoRouter createAppRouter({
  required AuthRepository authRepository,
  required FinanceRepository financeRepository,
  required bool Function() isDarkMode,
  required VoidCallback onToggleTheme,
}) {
  final authVm = AuthViewModel(authRepository: authRepository);
  final dashboardVm = DashboardViewModel(financeRepository: financeRepository);
  final sendVm = SendViewModel(financeRepository: financeRepository);
  final activityVm = ActivityViewModel(financeRepository: financeRepository);
  final kycVm = KycViewModel(financeRepository: financeRepository, authRepository: authRepository);

  return GoRouter(
    initialLocation: '/app',
    refreshListenable: authRepository,
    redirect: (context, state) {
      final signedIn = authRepository.isSignedIn;
      final path = state.uri.path;
      final isPublicRoute = path == '/welcome' || path == '/login' || path == '/signup';

      if (!signedIn && !isPublicRoute) return '/welcome';
      if (signedIn && isPublicRoute) return '/app';
      return null;
    },
    routes: [
      GoRoute(
        path: '/welcome',
        pageBuilder: (context, state) =>
            _fadeSlidePage(key: state.pageKey, child: const WelcomeView()),
      ),
      GoRoute(
        path: '/login',
        pageBuilder: (context, state) => _crossFadePage(
          key: state.pageKey,
          child: AuthView(viewModel: authVm, isSignup: false),
        ),
      ),
      GoRoute(
        path: '/signup',
        pageBuilder: (context, state) => _crossFadePage(
          key: state.pageKey,
          child: AuthView(viewModel: authVm, isSignup: true),
        ),
      ),
      StatefulShellRoute.indexedStack(
        pageBuilder: (context, state, navigationShell) => _fadeSlidePage(
          key: state.pageKey,
          child: AdaptiveShellScaffold(navigationShell: navigationShell),
        ),
        branches: [
          StatefulShellBranch(
            routes: [
              GoRoute(
                path: '/app',
                builder: (context, state) => DashboardView(viewModel: dashboardVm),
              ),
            ],
          ),
          StatefulShellBranch(
            routes: [
              GoRoute(
                path: '/send',
                builder: (context, state) => SendView(viewModel: sendVm),
              ),
            ],
          ),
          StatefulShellBranch(
            routes: [
              GoRoute(
                path: '/activity',
                builder: (context, state) => ActivityView(viewModel: activityVm),
              ),
            ],
          ),
          StatefulShellBranch(
            routes: [
              GoRoute(
                path: '/kyc',
                builder: (context, state) => KycView(
                  viewModel: kycVm,
                  isDarkMode: isDarkMode(),
                  onToggleTheme: onToggleTheme,
                ),
              ),
            ],
          ),
        ],
      ),
    ],
  );
}

class AdaptiveShellScaffold extends StatelessWidget {
  const AdaptiveShellScaffold({super.key, required this.navigationShell});

  final StatefulNavigationShell navigationShell;

  void _goBranch(int index) {
    navigationShell.goBranch(index, initialLocation: index == navigationShell.currentIndex);
  }

  @override
  Widget build(BuildContext context) {
    final c = FlColors.of(context);

    return LayoutBuilder(
      builder: (context, constraints) {
        final isWide = constraints.maxWidth > 600;
        if (isWide) {
          return Scaffold(
            body: Row(
              children: [
                NavigationRail(
                  selectedIndex: navigationShell.currentIndex,
                  onDestinationSelected: _goBranch,
                  minWidth: 84,
                  groupAlignment: -0.85,
                  labelType: NavigationRailLabelType.all,
                  backgroundColor: c.paper,
                  indicatorColor: c.spring,
                  leading: const Padding(
                    padding: EdgeInsets.symmetric(vertical: 16),
                    child: FlLogo(fontSize: 20),
                  ),
                  destinations: const [
                    NavigationRailDestination(
                      icon: Icon(Icons.home_outlined),
                      selectedIcon: Icon(Icons.home_rounded),
                      label: Text('Home'),
                    ),
                    NavigationRailDestination(
                      icon: Icon(Icons.north_east_rounded),
                      label: Text('Send'),
                    ),
                    NavigationRailDestination(
                      icon: Icon(Icons.receipt_long_outlined),
                      selectedIcon: Icon(Icons.receipt_long),
                      label: Text('Activity'),
                    ),
                    NavigationRailDestination(
                      icon: Icon(Icons.verified_user_outlined),
                      selectedIcon: Icon(Icons.verified_user),
                      label: Text('Account'),
                    ),
                  ],
                ),
                const VerticalDivider(width: 1),
                Expanded(
                  child: Center(
                    child: ConstrainedBox(
                      constraints: const BoxConstraints(maxWidth: 1080),
                      child: _TabTransitionBody(navigationShell: navigationShell),
                    ),
                  ),
                ),
              ],
            ),
          );
        }

        return Scaffold(
          body: _TabTransitionBody(navigationShell: navigationShell),
          bottomNavigationBar: FlAnimatedBottomNav(
            currentIndex: navigationShell.currentIndex,
            onTap: _goBranch,
            items: const [
              FlNavItem(label: 'Home', icon: Icons.home_outlined, selectedIcon: Icons.home_rounded),
              FlNavItem(
                label: 'Send',
                icon: Icons.north_east_rounded,
                selectedIcon: Icons.north_east_rounded,
              ),
              FlNavItem(
                label: 'Activity',
                icon: Icons.receipt_long_outlined,
                selectedIcon: Icons.receipt_long,
              ),
              FlNavItem(
                label: 'Account',
                icon: Icons.verified_user_outlined,
                selectedIcon: Icons.verified_user,
              ),
            ],
          ),
        );
      },
    );
  }
}

CustomTransitionPage<void> _fadeSlidePage({required LocalKey key, required Widget child}) {
  return CustomTransitionPage<void>(
    key: key,
    transitionDuration: const Duration(milliseconds: 220),
    reverseTransitionDuration: const Duration(milliseconds: 180),
    child: child,
    transitionsBuilder: (context, animation, secondaryAnimation, child) {
      final curved = CurvedAnimation(parent: animation, curve: Curves.easeOutCubic);
      return FadeTransition(
        opacity: curved,
        child: SlideTransition(
          position: Tween<Offset>(begin: const Offset(0.035, 0), end: Offset.zero).animate(curved),
          child: child,
        ),
      );
    },
  );
}

CustomTransitionPage<void> _crossFadePage({required LocalKey key, required Widget child}) {
  return CustomTransitionPage<void>(
    key: key,
    transitionDuration: const Duration(milliseconds: 160),
    reverseTransitionDuration: const Duration(milliseconds: 140),
    child: child,
    transitionsBuilder: (context, animation, secondaryAnimation, child) {
      return FadeTransition(
        opacity: CurvedAnimation(parent: animation, curve: Curves.easeOut),
        child: child,
      );
    },
  );
}

class _TabTransitionBody extends StatelessWidget {
  const _TabTransitionBody({required this.navigationShell});

  final StatefulNavigationShell navigationShell;

  @override
  Widget build(BuildContext context) {
    return AnimatedSwitcher(
      duration: const Duration(milliseconds: 160),
      switchInCurve: Curves.easeOut,
      switchOutCurve: Curves.easeIn,
      child: KeyedSubtree(key: ValueKey<int>(navigationShell.currentIndex), child: navigationShell),
    );
  }
}
