import 'package:flutter/material.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

import '../../core/config/app_config.dart';
import '../../data/models/money_models.dart';
import '../../data/models/onboarding_models.dart';
import '../../data/services/backend_api.dart';

class AppState extends ChangeNotifier {
  AppState({BackendApi? api}) : _api = api ?? BackendApi();

  final BackendApi _api;

  ThemeMode _themeMode = ThemeMode.light;
  ThemeMode get themeMode => _themeMode;

  bool _hideBalances = false;
  bool get hideBalances => _hideBalances;

  bool _loading = false;
  bool get loading => _loading;

  String? _error;
  String? get error => _error;

  OnboardingStatus? _onboarding;
  OnboardingStatus? get onboarding => _onboarding;

  ComplianceTasksResponse? _compliance;
  ComplianceTasksResponse? get compliance => _compliance;

  List<WalletRow> _wallets = const [];
  List<WalletRow> get wallets => _wallets;

  final Map<String, double> _walletUsdBalances = {};
  Map<String, double> get walletUsdBalances => _walletUsdBalances;

  List<VirtualAccountRow> _virtualAccounts = const [];
  List<VirtualAccountRow> get virtualAccounts => _virtualAccounts;

  List<RecipientRow> _recipients = const [];
  List<RecipientRow> get recipients => _recipients;

  List<TransferRow> _transfers = const [];
  List<TransferRow> get transfers => _transfers;

  List<AvailableBankChannel> _availableChannels = const [];
  List<AvailableBankChannel> get availableChannels => _availableChannels;

  RuntimeConfig? _runtimeConfig;
  RuntimeConfig? get runtimeConfig => _runtimeConfig;

  bool get isSignedIn =>
      AppConfig.hasSupabaseConfig &&
      Supabase.instance.client.auth.currentSession != null;

  String get userEmail =>
      Supabase.instance.client.auth.currentUser?.email ?? 'account@fandl.app';

  String get userName =>
      (Supabase.instance.client.auth.currentUser?.userMetadata?['full_name'] ??
              userEmail.split('@').first)
          .toString();

  bool get needsOnboarding =>
      _onboarding == null || _onboarding!.dueAccountId == null;

  double get totalUsdBalance {
    if (_walletUsdBalances.isEmpty) return 0;
    return _walletUsdBalances.values.fold(0, (a, b) => a + b);
  }

  WalletRow? get primaryWallet {
    for (final w in _wallets) {
      if (w.isPrimary) return w;
    }
    return _wallets.isNotEmpty ? _wallets.first : null;
  }

  void toggleThemeMode() {
    _themeMode =
        _themeMode == ThemeMode.light ? ThemeMode.dark : ThemeMode.light;
    notifyListeners();
  }

  void toggleHideBalances() {
    _hideBalances = !_hideBalances;
    notifyListeners();
  }

  void clearError() {
    _error = null;
    notifyListeners();
  }

  Future<void> bootstrap({bool sync = false}) async {
    if (!isSignedIn) return;
    _loading = true;
    _error = null;
    notifyListeners();

    try {
      final results = await Future.wait([
        _api.getOnboardingStatus(sync: sync),
        _api.getRuntimeConfig().catchError(
              (_) => const RuntimeConfig(
                defaultSettlementRail: 'bsc',
                isSandbox: false,
                enableSandboxTools: false,
              ),
            ),
      ]);
      _onboarding = results[0] as OnboardingStatus;
      _runtimeConfig = results[1] as RuntimeConfig;

      if (_onboarding?.dueAccountId != null) {
        await Future.wait([
          refreshDashboard(sync: sync),
          refreshCompliance(sync: sync),
        ]);
      }
    } catch (e) {
      _error = e.toString();
    } finally {
      _loading = false;
      notifyListeners();
    }
  }

  Future<void> refreshDashboard({bool sync = false}) async {
    final results = await Future.wait([
      _api.listWallets(sync: sync),
      _api.listVirtualAccounts(sync: sync),
      _api.listRecipients(sync: sync),
      _api.listTransfers(sync: sync),
      _api.getAvailableBankChannels(
        accountType: _onboarding?.accountType,
        onlyAvailable: true,
      ),
    ]);

    _wallets = results[0] as List<WalletRow>;
    _virtualAccounts = results[1] as List<VirtualAccountRow>;
    _recipients = results[2] as List<RecipientRow>;
    _transfers = results[3] as List<TransferRow>;
    _availableChannels = results[4] as List<AvailableBankChannel>;

    await Future.wait(
      _wallets.map((w) async {
        try {
          final bal = await _api.getWalletBalance(w.id);
          final usd = double.tryParse(
                (bal['total_usd'] ?? bal['usd_value'] ?? bal['balance'] ?? '0')
                    .toString(),
              ) ??
              0;
          _walletUsdBalances[w.id] = usd;
        } catch (_) {}
      }),
    );
    notifyListeners();
  }

  Future<void> refreshCompliance({bool sync = false}) async {
    _compliance = await _api.getComplianceTasks(sync: sync);
    _onboarding = await _api.getOnboardingStatus(sync: sync);
    notifyListeners();
  }

  Future<void> signOut() async {
    if (AppConfig.hasSupabaseConfig) {
      await Supabase.instance.client.auth.signOut();
    }
    _onboarding = null;
    _compliance = null;
    _wallets = const [];
    _walletUsdBalances.clear();
    _virtualAccounts = const [];
    _recipients = const [];
    _transfers = const [];
    _availableChannels = const [];
    notifyListeners();
  }

  BackendApi get api => _api;
}
