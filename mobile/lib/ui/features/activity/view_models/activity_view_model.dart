import 'package:flutter/foundation.dart';

import 'package:fandl_mobile/data/models/money_models.dart';
import 'package:fandl_mobile/data/repositories/finance_repository.dart';
import 'package:fandl_mobile/data/services/api_client.dart';

class ActivityViewModel extends ChangeNotifier {
  ActivityViewModel({required FinanceRepository financeRepository}) : _finance = financeRepository;

  final FinanceRepository _finance;

  bool _isLoading = false;
  bool get isLoading => _isLoading;

  String? _error;
  String? get error => _error;

  List<TransferModel> _transfers = const [];
  List<TransferModel> get transfers => _transfers;

  String _filter = 'all';
  String get filter => _filter;

  String _query = '';
  String get query => _query;

  void setFilter(String value) {
    _filter = value;
    notifyListeners();
  }

  void setQuery(String value) {
    _query = value.trim().toLowerCase();
    notifyListeners();
  }

  List<TransferModel> get filteredTransfers {
    return _transfers.where((t) {
      if (_filter == 'in' && !t.isIncoming) return false;
      if (_filter == 'out' && t.isIncoming) return false;
      if (_query.isNotEmpty) {
        final hay = '${t.counterparty} ${t.description} ${t.currency} ${t.status}'.toLowerCase();
        if (!hay.contains(_query)) return false;
      }
      return true;
    }).toList();
  }

  Future<void> load({bool sync = false}) async {
    _isLoading = true;
    _error = null;
    notifyListeners();

    try {
      final onboarding = await _finance.getOnboardingStatus();
      if (!onboarding.hasAccount) {
        _transfers = const [];
        return;
      }
      _transfers = await _finance.getTransfers(sync: sync);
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
