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

  final Map<String, double> _currencyBalances = {};
  Map<String, double> get currencyBalances => _currencyBalances;

  List<MapEntry<String, double>> get balanceEntries {
    final list = _currencyBalances.entries
        .where((e) => e.value.abs() > 0.000001)
        .toList();
    list.sort((a, b) => b.value.compareTo(a.value));
    return list;
  }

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
      (_runtimeConfig?.isSandbox ?? false) ? 'USDC' : 'USDT';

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
      final statusFuture = _api.getOnboardingStatus(sync: sync);
      final configFuture = _api.getRuntimeConfig().catchError(
        (_) => const RuntimeConfig(
          defaultSettlementRail: 'bnb',
          isSandbox: false,
          enableSandboxTools: false,
        ),
      );
      _onboarding = await statusFuture;
      _runtimeConfig = await configFuture;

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
          onlyAvailable: false,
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

    const usdPeggedCurrencies = {'USD', 'USDC', 'USDT', 'DAI', 'USDS', 'PYUSD'};
    final aggregatedBalances = <String, double>{};
    final refreshedUsdBalances = <String, double>{};
    await Future.wait(
      _wallets.map((wallet) async {
        try {
          final rawBalance = await _api.getWalletBalance(wallet.id);
          final byCurrency = parseWalletBalances(rawBalance);
          var usdSum = 0.0;
          for (final entry in byCurrency.entries) {
            aggregatedBalances[entry.key] =
                (aggregatedBalances[entry.key] ?? 0) + entry.value;
            if (usdPeggedCurrencies.contains(entry.key)) {
              usdSum += entry.value;
            }
          }
          refreshedUsdBalances[wallet.id] = usdSum;
          if (kDebugMode) {
            debugPrint(
              '[AppState] Balance ${wallet.id}: $byCurrency (usd=$usdSum)',
            );
          }
        } catch (e) {
          if (kDebugMode) {
            debugPrint('[AppState] Balance for ${wallet.id} failed: $e');
          }
        }
      }),
    );
    _walletUsdBalances
      ..clear()
      ..addAll(refreshedUsdBalances);
    _currencyBalances
      ..clear()
      ..addAll(aggregatedBalances);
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

  /// Requests an endorsement and returns its hosted verification URL if opened.
  Future<({EndorsementRequestResponse response, String? verificationUrl})>
  requestEndorsementWithLink(String code) async {
    final response = await _api.requestEndorsement(code);
    String? verificationUrl;
    if (response.openSubmissionId != null &&
        response.openSubmissionId!.isNotEmpty) {
      verificationUrl = await _api.getSubmissionLink(
        response.openSubmissionId!,
      );
    }
    await refreshCompliance(sync: true);
    return (response: response, verificationUrl: verificationUrl);
  }

  Future<void> signOut() async {
    if (AppConfig.hasSupabaseConfig) {
      try {
        await Supabase.instance.client.auth.signOut();
      } catch (_) {
        // Ignore when Supabase is uninitialized (e.g. unit tests).
      }
    }
    _onboarding = null;
    _compliance = null;
    _wallets = const [];
    _walletUsdBalances.clear();
    _currencyBalances.clear();
    _virtualAccounts = const [];
    _recipients = const [];
    _transfers = const [];
    _availableChannels = const [];
    _withdrawalChannels = const [];
    notifyListeners();
  }

  BackendApi get api => _api;
}
