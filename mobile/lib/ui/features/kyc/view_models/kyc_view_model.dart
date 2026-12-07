import 'package:flutter/foundation.dart';

import 'package:fandl_mobile/data/models/money_models.dart';
import 'package:fandl_mobile/data/repositories/auth_repository.dart';
import 'package:fandl_mobile/data/repositories/finance_repository.dart';
import 'package:fandl_mobile/data/services/api_client.dart';

class KycViewModel extends ChangeNotifier {
  KycViewModel({
    required FinanceRepository financeRepository,
    required AuthRepository authRepository,
  }) : _finance = financeRepository,
       _auth = authRepository;

  final FinanceRepository _finance;
  final AuthRepository _auth;

  bool _isLoading = false;
  bool get isLoading => _isLoading;

  String? _error;
  String? get error => _error;

  String? _notice;
  String? get notice => _notice;

  OnboardingStatus? _status;
  OnboardingStatus? get status => _status;

  List<MetaCountry> _countries = const [];
  List<MetaCountry> get countries => _countries;

  List<MetaCategory> _categories = const [];
  List<MetaCategory> get categories => _categories;

  List<WalletModel> _wallets = const [];
  List<WalletModel> get wallets => _wallets;

  List<VirtualAccountModel> _virtualAccounts = const [];
  List<VirtualAccountModel> get virtualAccounts => _virtualAccounts;

  List<FxMarket> _fxMarkets = const [];
  List<FxMarket> get fxMarkets => _fxMarkets;

  ComplianceTasksResponse? _compliance;
  ComplianceTasksResponse? get compliance => _compliance;

  Future<void> load({String accountType = 'individual', bool sync = false}) async {
    _isLoading = true;
    _error = null;
    notifyListeners();

    try {
      final metaResults = await Future.wait<Object>([
        _finance.getCountries(),
        _finance.getCategories(accountType),
        _finance.getFxMarkets(),
        _finance.getOnboardingStatus(sync: sync),
      ]);
      _countries = metaResults[0] as List<MetaCountry>;
      _categories = metaResults[1] as List<MetaCategory>;
      _fxMarkets = metaResults[2] as List<FxMarket>;
      _status = metaResults[3] as OnboardingStatus;

      if (_status?.hasAccount == true) {
        final accountResults = await Future.wait<Object>([
          _finance.getWallets(sync: sync),
          _finance.getVirtualAccounts(sync: sync),
          _finance.getComplianceTasks(sync: sync),
        ]);
        _wallets = accountResults[0] as List<WalletModel>;
        _virtualAccounts = accountResults[1] as List<VirtualAccountModel>;
        _compliance = accountResults[2] as ComplianceTasksResponse;
      }
    } on ApiException catch (e) {
      _error = e.message;
    } catch (e) {
      _error = e.toString();
    } finally {
      _isLoading = false;
      notifyListeners();
    }
  }

  Future<void> loadCategories(String accountType) async {
    try {
      _categories = await _finance.getCategories(accountType);
      notifyListeners();
    } catch (_) {
      // Preserve current categories on transient error
    }
  }

  Future<void> submitOnboarding({
    required String accountType,
    required String country,
    required String category,
    required String fullName,
  }) async {
    _isLoading = true;
    _error = null;
    _notice = null;
    notifyListeners();

    try {
      _status = await _finance.createAccount(
        accountType: accountType,
        country: country,
        category: category,
        fullName: fullName,
      );
      _notice = 'Due account created. Accept Terms & complete verification below.';
      await load(accountType: accountType, sync: true);
    } on ApiException catch (e) {
      _error = e.message;
    } catch (e) {
      _error = e.toString();
    } finally {
      _isLoading = false;
      notifyListeners();
    }
  }

  Future<String?> fetchTosUrl() async {
    _error = null;
    try {
      return await _finance.acceptTos();
    } on ApiException catch (e) {
      _error = e.message;
      notifyListeners();
      return null;
    }
  }

  Future<String?> fetchKycUrl() async {
    _error = null;
    try {
      return await _finance.getKycHostedLink();
    } on ApiException catch (e) {
      _error = e.message;
      notifyListeners();
      return null;
    }
  }

  Future<void> provisionVaultWallet() async {
    _isLoading = true;
    _error = null;
    _notice = null;
    notifyListeners();

    try {
      final wallet = await _finance.createVaultWallet();
      _wallets = [wallet, ..._wallets];
      _notice = 'Due MPC Vault wallet provisioned.';
    } on ApiException catch (e) {
      _error = e.message;
    } finally {
      _isLoading = false;
      notifyListeners();
    }
  }

  Future<void> openVirtualAccount(String currencyIn) async {
    if (_wallets.isEmpty) {
      _error = 'Create a settlement wallet first.';
      notifyListeners();
      return;
    }

    _isLoading = true;
    _error = null;
    _notice = null;
    notifyListeners();

    try {
      final primary = _wallets.firstWhere((w) => w.isPrimary, orElse: () => _wallets.first);
      final va = await _finance.createVirtualAccount(currencyIn: currencyIn, walletId: primary.id);
      _virtualAccounts = [va, ..._virtualAccounts];
      _notice = '$currencyIn virtual account created.';
    } on ApiException catch (e) {
      _error = e.message;
    } finally {
      _isLoading = false;
      notifyListeners();
    }
  }

  Future<void> signOut() => _auth.signOut();
}
