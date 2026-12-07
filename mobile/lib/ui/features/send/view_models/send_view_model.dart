import 'package:flutter/foundation.dart';

import 'package:fandl_mobile/data/models/money_models.dart';
import 'package:fandl_mobile/data/repositories/finance_repository.dart';
import 'package:fandl_mobile/data/services/api_client.dart';

class SendViewModel extends ChangeNotifier {
  SendViewModel({required FinanceRepository financeRepository}) : _finance = financeRepository;

  final FinanceRepository _finance;

  bool _isLoading = false;
  bool get isLoading => _isLoading;

  bool _isSending = false;
  bool get isSending => _isSending;

  String? _error;
  String? get error => _error;

  String? _success;
  String? get success => _success;

  List<WalletModel> _wallets = const [];
  List<WalletModel> get wallets => _wallets;

  List<RecipientModel> _recipients = const [];
  List<RecipientModel> get recipients => _recipients;

  FxQuote? _quote;
  FxQuote? get quote => _quote;

  Future<void> load() async {
    _isLoading = true;
    _error = null;
    notifyListeners();

    try {
      final onboarding = await _finance.getOnboardingStatus();
      if (!onboarding.hasAccount) {
        _wallets = const [];
        _recipients = const [];
        return;
      }
      final results = await Future.wait<Object>([_finance.getWallets(), _finance.getRecipients()]);
      _wallets = results[0] as List<WalletModel>;
      _recipients = results[1] as List<RecipientModel>;
    } on ApiException catch (e) {
      _error = e.message;
    } catch (e) {
      _error = e.toString();
    } finally {
      _isLoading = false;
      notifyListeners();
    }
  }

  Future<void> fetchQuote({
    required String sourceCurrency,
    required String sourceRail,
    required String destinationCurrency,
    required String destinationRail,
    required String amount,
  }) async {
    _error = null;
    _success = null;
    _quote = null;
    _isLoading = true;
    notifyListeners();

    try {
      _quote = await _finance.quoteTransfer(
        sourceCurrency: sourceCurrency,
        sourceRail: sourceRail,
        destinationCurrency: destinationCurrency,
        destinationRail: destinationRail,
        amount: amount.trim(),
      );
    } on ApiException catch (e) {
      _error = e.message;
    } catch (e) {
      _error = e.toString();
    } finally {
      _isLoading = false;
      notifyListeners();
    }
  }

  Future<bool> sendTransfer({
    required String recipientId,
    required String walletId,
    String description = 'F&L Mobile Transfer',
  }) async {
    final currentQuote = _quote;
    if (currentQuote == null) return false;

    _isSending = true;
    _error = null;
    _success = null;
    notifyListeners();

    try {
      final idempotencyKey = 'mob-${DateTime.now().microsecondsSinceEpoch}';
      final res = await _finance.createTransfer(
        quoteToken: currentQuote.quoteToken,
        recipientId: recipientId,
        walletId: walletId,
        idempotencyKey: idempotencyKey,
        description: description,
      );
      _success = 'Transfer submitted (${res.transfer.status}).';
      _quote = null;
      return true;
    } on ApiException catch (e) {
      _error = e.message;
      return false;
    } catch (e) {
      _error = e.toString();
      return false;
    } finally {
      _isSending = false;
      notifyListeners();
    }
  }

  Future<bool> addRecipient({
    required String label,
    required String schema,
    required Map<String, dynamic> details,
  }) async {
    _error = null;
    _isLoading = true;
    notifyListeners();

    try {
      final created = await _finance.createRecipient(
        label: label.trim(),
        schema: schema,
        details: details,
      );
      _recipients = [created, ..._recipients];
      _success = 'Recipient "${created.label}" added.';
      return true;
    } on ApiException catch (e) {
      _error = e.message;
      return false;
    } catch (e) {
      _error = e.toString();
      return false;
    } finally {
      _isLoading = false;
      notifyListeners();
    }
  }
}
