import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';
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

  List<WithdrawalChannel> _withdrawalChannels = const [];
  List<WithdrawalChannel> get withdrawalChannels => _withdrawalChannels;

  RuntimeConfig? _runtimeConfig;
  RuntimeConfig? get runtimeConfig => _runtimeConfig;

  String get settlementRail => _runtimeConfig?.defaultSettlementRail ?? 'bnb';

  String get settlementCurrency =>
      _runtimeConfig?.effectiveSettlementCurrency ?? 'USDT';

  bool get isSignedIn {
    if (!AppConfig.hasSupabaseConfig) return false;
    try {
      return Supabase.instance.client.auth.currentSession != null;
    } catch (_) {
      return false;
    }
  }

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
    _themeMode = _themeMode == ThemeMode.light
        ? ThemeMode.dark
        : ThemeMode.light;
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
            defaultSettlementRail: 'bnb',
            defaultSettlementCurrency: 'USDT',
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
    String? firstError;

    Future<T> loadSafe<T>(String label, Future<T> future, T fallback) async {
      try {
        return await future;
      } catch (e) {
        if (kDebugMode) debugPrint('[AppState] $label failed: $e');
        firstError ??= '$label: $e';
        return fallback;
      }
    }

    final results = await Future.wait([
      loadSafe('Wallets', _api.listWallets(sync: sync), _wallets),
      loadSafe(
        'Virtual accounts',
        _api.listVirtualAccounts(sync: sync),
        _virtualAccounts,
      ),
      loadSafe('Recipients', _api.listRecipients(sync: sync), _recipients),
      loadSafe('Transfers', _api.listTransfers(sync: sync), _transfers),
      loadSafe(
        'Channels',
        _api.getChannelsBundle(
          accountType: _onboarding?.accountType,
          onlyAvailable: true,
          preferredCurrency: settlementCurrency,
        ),
        (
          bankChannels: _availableChannels,
          withdrawalChannels: _withdrawalChannels,
        ),
      ),
    ]);

    _wallets = results[0] as List<WalletRow>;
    _virtualAccounts = results[1] as List<VirtualAccountRow>;
    _recipients = results[2] as List<RecipientRow>;
    _transfers = results[3] as List<TransferRow>;
    final bundle =
        results[4]
            as ({
              List<AvailableBankChannel> bankChannels,
              List<WithdrawalChannel> withdrawalChannels,
            });
    _availableChannels = bundle.bankChannels;
    _withdrawalChannels = bundle.withdrawalChannels;
    _error = firstError;

    await Future.wait(
      _wallets.map((w) async {
        try {
          final bal = await _api.getWalletBalance(w.id);
          final parsed = parseWalletBalanceUsd(bal);
          _walletUsdBalances[w.id] = parsed;
          if (kDebugMode) {
            debugPrint('[AppState] Balance ${w.id}: $parsed (raw=$bal)');
          }
        } catch (e) {
          if (kDebugMode) {
            debugPrint('[AppState] Balance for ${w.id} failed: $e');
          }
        }
      }),
    );
    notifyListeners();
  }

  Future<void> refreshCompliance({bool sync = false}) async {
    try {
      _compliance = await _api.getComplianceTasks(sync: sync);
    } catch (e) {
      if (kDebugMode) debugPrint('[AppState] Compliance tasks failed: $e');
    }
    try {
      _onboarding = await _api.getOnboardingStatus(sync: sync);
    } catch (e) {
      if (kDebugMode) debugPrint('[AppState] Onboarding status failed: $e');
    }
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
    _withdrawalChannels = const [];
    notifyListeners();
  }

  BackendApi get api => _api;
}
