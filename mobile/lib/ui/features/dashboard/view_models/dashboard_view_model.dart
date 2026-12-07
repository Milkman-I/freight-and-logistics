import 'package:flutter/foundation.dart';

import 'package:fandl_mobile/data/models/money_models.dart';
import 'package:fandl_mobile/data/repositories/finance_repository.dart';
import 'package:fandl_mobile/data/services/api_client.dart';

class DashboardViewModel extends ChangeNotifier {
  DashboardViewModel({required FinanceRepository financeRepository}) : _finance = financeRepository;

  final FinanceRepository _finance;

  bool _isLoading = false;
  bool get isLoading => _isLoading;

  String? _error;
  String? get error => _error;

  OnboardingStatus? _onboarding;
  OnboardingStatus? get onboarding => _onboarding;

  List<WalletModel> _wallets = const [];
  List<WalletModel> get wallets => _wallets;

  List<VirtualAccountModel> _virtualAccounts = const [];
  List<VirtualAccountModel> get virtualAccounts => _virtualAccounts;

  List<TransferModel> _transfers = const [];
  List<TransferModel> get transfers => _transfers;

  double _totalUsdBalance = 0;
  double get totalUsdBalance => _totalUsdBalance;

  Future<void> load({bool sync = false}) async {
    _isLoading = true;
    _error = null;
    notifyListeners();

    try {
      _onboarding = await _finance.getOnboardingStatus(sync: sync);
      if (_onboarding?.hasAccount != true) {
        _wallets = const [];
        _virtualAccounts = const [];
        _transfers = const [];
        _totalUsdBalance = 0;
        return;
      }

      final results = await Future.wait<Object>([
        _finance.getWallets(sync: sync),
        _finance.getVirtualAccounts(sync: sync),
        _finance.getTransfers(sync: sync),
      ]);

      _wallets = results[0] as List<WalletModel>;
      _virtualAccounts = results[1] as List<VirtualAccountModel>;
      _transfers = results[2] as List<TransferModel>;

      if (_wallets.isNotEmpty) {
        final primary = _wallets.firstWhere((w) => w.isPrimary, orElse: () => _wallets.first);
        try {
          final balance = await _finance.getWalletBalance(primary.id);
          _totalUsdBalance = balance.usdMajor;
        } catch (_) {
          // Keep previous balance if transient balance lookup fails
        }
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
}
