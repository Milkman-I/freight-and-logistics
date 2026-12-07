import '../models/money_models.dart';
import '../services/api_client.dart';

class FinanceRepository {
  FinanceRepository({required ApiClient apiClient}) : _api = apiClient;

  final ApiClient _api;

  Future<List<MetaCountry>> getCountries() async {
    final data = await _api.get('/api/meta/countries', auth: false);
    final list = (data as List<dynamic>? ?? const []).whereType<Map<String, dynamic>>();
    return list.map(MetaCountry.fromJson).toList();
  }

  Future<List<MetaCategory>> getCategories(String accountType) async {
    final data = await _api.get('/api/meta/categories?account_type=$accountType', auth: false);
    final list = (data as List<dynamic>? ?? const []).whereType<Map<String, dynamic>>();
    return list.map(MetaCategory.fromJson).toList();
  }

  Future<List<FxMarket>> getFxMarkets() async {
    final data = await _api.get('/api/fx/markets', auth: false);
    final list = (data as List<dynamic>? ?? const []).whereType<Map<String, dynamic>>();
    return list.map(FxMarket.fromJson).toList();
  }

  Future<OnboardingStatus> getOnboardingStatus({bool sync = false}) async {
    final data = await _api.get('/api/onboarding/status?sync=$sync');
    return OnboardingStatus.fromJson(data as Map<String, dynamic>);
  }

  Future<OnboardingStatus> createAccount({
    required String accountType,
    required String country,
    required String category,
    required String fullName,
  }) async {
    await _api.post(
      '/api/onboarding/account',
      body: {
        'account_type': accountType,
        'country': country,
        'category': category,
        'full_name': fullName,
      },
    );
    return getOnboardingStatus(sync: true);
  }

  Future<String?> acceptTos() async {
    final data = await _api.post('/api/onboarding/tos-link') as Map<String, dynamic>?;
    return data?['url'] as String? ?? data?['tos_url'] as String?;
  }

  Future<String?> getKycHostedLink() async {
    final data = await _api.post('/api/compliance/hosted-link') as Map<String, dynamic>?;
    return data?['url'] as String?;
  }

  Future<ComplianceTasksResponse> getComplianceTasks({bool sync = false}) async {
    final data = await _api.get('/api/compliance/tasks?sync=$sync');
    return ComplianceTasksResponse.fromJson(data as Map<String, dynamic>);
  }

  Future<List<WalletModel>> getWallets({bool sync = false}) async {
    final data = await _api.get('/api/wallets?sync=$sync');
    final list = (data as List<dynamic>? ?? const []).whereType<Map<String, dynamic>>();
    return list.map(WalletModel.fromJson).toList();
  }

  Future<WalletBalance> getWalletBalance(String walletId) async {
    final data = await _api.get('/api/wallets/$walletId/balance');
    return WalletBalance.fromJson(data as Map<String, dynamic>);
  }

  Future<WalletModel> createVaultWallet() async {
    final data = await _api.post('/api/wallets/vault');
    return WalletModel.fromJson(data as Map<String, dynamic>);
  }

  Future<WalletModel> addExternalWallet({
    required String address,
    String networkFamily = 'evm',
  }) async {
    final data = await _api.post(
      '/api/wallets/external',
      body: {'address': address, 'network_family': networkFamily},
    );
    return WalletModel.fromJson(data as Map<String, dynamic>);
  }

  Future<List<VirtualAccountModel>> getVirtualAccounts({bool sync = false}) async {
    final data = await _api.get('/api/virtual-accounts?sync=$sync');
    final list = (data as List<dynamic>? ?? const []).whereType<Map<String, dynamic>>();
    return list.map(VirtualAccountModel.fromJson).toList();
  }

  Future<VirtualAccountModel> createVirtualAccount({
    required String currencyIn,
    required String walletId,
  }) async {
    final isEur = currencyIn.toUpperCase() == 'EUR';
    final data = await _api.post(
      '/api/virtual-accounts',
      body: {
        'schema_in': isEur ? 'sepa' : 'ach',
        'currency_in': isEur ? 'EUR' : 'USD',
        'currency_out': isEur ? 'EURC' : 'USDC',
        'wallet_id': walletId,
      },
    );
    return VirtualAccountModel.fromJson(data as Map<String, dynamic>);
  }

  Future<List<RecipientModel>> getRecipients({bool sync = false}) async {
    final data = await _api.get('/api/recipients?sync=$sync');
    final list = (data as List<dynamic>? ?? const []).whereType<Map<String, dynamic>>();
    return list.map(RecipientModel.fromJson).toList();
  }

  Future<RecipientModel> createRecipient({
    required String label,
    required String schema,
    required Map<String, dynamic> details,
  }) async {
    final data = await _api.post(
      '/api/recipients',
      body: {'label': label, 'schema': schema, 'details': details},
    );
    return RecipientModel.fromJson(data as Map<String, dynamic>);
  }

  Future<List<TransferModel>> getTransfers({bool sync = false}) async {
    final data = await _api.get('/api/transfers?sync=$sync');
    final list = (data as List<dynamic>? ?? const []).whereType<Map<String, dynamic>>();
    return list.map(TransferModel.fromJson).toList();
  }

  Future<FxQuote> quoteTransfer({
    required String sourceCurrency,
    required String sourceRail,
    required String destinationCurrency,
    required String destinationRail,
    required String amount,
  }) async {
    final data = await _api.post(
      '/api/transfers/quote',
      body: {
        'source': {'rail': sourceRail, 'currency': sourceCurrency, 'amount': amount},
        'destination': {'rail': destinationRail, 'currency': destinationCurrency},
      },
    );
    return FxQuote.fromJson(data as Map<String, dynamic>);
  }

  Future<CreateTransferResponse> createTransfer({
    required String quoteToken,
    required String recipientId,
    required String walletId,
    required String idempotencyKey,
    String description = 'F&L Mobile Transfer',
  }) async {
    final data = await _api.post(
      '/api/transfers',
      body: {
        'quote_token': quoteToken,
        'recipient_id': recipientId,
        'wallet_id': walletId,
        'idempotency_key': idempotencyKey,
        'description': description,
      },
    );
    return CreateTransferResponse.fromJson(data as Map<String, dynamic>);
  }
}
