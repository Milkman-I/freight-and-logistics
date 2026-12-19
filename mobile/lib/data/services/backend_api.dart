import '../models/money_models.dart';
import '../models/onboarding_models.dart';
import 'api_client.dart';

class BackendApi {
  BackendApi({ApiClient? client}) : _client = client ?? ApiClient();

  final ApiClient _client;

  // ---------- Meta ----------

  Future<RuntimeConfig> getRuntimeConfig() async {
    final res = await _client.request('/api/meta/config', auth: false);
    return RuntimeConfig.fromJson(res as Map<String, dynamic>);
  }

  Future<List<MetaCategory>> getCategories(String accountType) async {
    final res = await _client.request(
      '/api/meta/categories?account_type=${Uri.encodeComponent(accountType)}',
      auth: false,
    );
    return _extractList(res, ['items'])
        .map((e) {
          final code = (e['code'] ?? '').toString();
          return MetaCategory(
            code: code,
            name: (e['name'] ?? _formatCode(code)).toString(),
          );
        })
        .where((c) => c.code.isNotEmpty)
        .toList();
  }

  Future<List<MetaCountry>> getCountries() async {
    final res = await _client.request('/api/meta/countries', auth: false);
    final list = _extractList(res, ['items'])
        .where((e) => e['isSupported'] != false)
        .map((e) {
          final code = (e['code2'] ?? e['code'] ?? '').toString().toUpperCase();
          return MetaCountry(
            code: code,
            name: (e['nameIso'] ?? e['name'] ?? code).toString(),
            currency: e['currency'] as String?,
          );
        })
        .where((c) => c.code.isNotEmpty)
        .toList();
    list.sort((a, b) => a.name.compareTo(b.name));
    return list;
  }

  Future<
    ({
      List<AvailableBankChannel> bankChannels,
      List<WithdrawalChannel> withdrawalChannels,
    })
  >
  getChannelsBundle({
    String? accountType,
    bool onlyAvailable = false,
    String? preferredCurrency,
  }) async {
    final res = await _client.request(
      '/api/meta/channels?only_available=$onlyAvailable',
      auth: onlyAvailable,
    );
    final rawList = _extractList(res, ['channels', 'items']);

    final stables = <String>{};
    for (final ch in rawList) {
      final cur = (ch['currencyCode'] ?? '').toString().toUpperCase();
      final rail = (ch['rail'] ?? '').toString().toLowerCase();
      if (['USDC', 'EURC', 'USDT', 'BRLA'].contains(cur) && rail.isNotEmpty) {
        stables.add(cur);
      }
    }
    final preferred = preferredCurrency?.trim().toUpperCase();
    final defaultStable = (preferred != null && stables.contains(preferred))
        ? preferred
        : ['USDT', 'USDC', 'EURC', 'BRLA'].firstWhere(
            (c) => stables.contains(c),
            orElse: () => preferred ?? 'USDT',
          );

    const priority = [
      'USD',
      'EUR',
      'GBP',
      'AED',
      'AUD',
      'MXN',
      'BRL',
      'COP',
      'NGN',
    ];
    final byKey = <String, AvailableBankChannel>{};
    final withdrawals = <WithdrawalChannel>[];

    for (final ch in rawList) {
      final type = ch['type']?.toString();
      final chAccType = ch['accountType']?.toString();
      if (accountType != null &&
          chAccType != null &&
          chAccType != 'any' &&
          chAccType != accountType) {
        continue;
      }

      final currencyCode = (ch['currencyCode'] ?? '').toString().toUpperCase();
      final rail = (ch['rail'] ?? '').toString();
      final rs = ch['railSettings'] is Map
          ? Map<String, dynamic>.from(ch['railSettings'] as Map)
          : const <String, dynamic>{};
      final allSchemas = extractStringList(rs['schemas']);

      if (type == 'withdrawal' && currencyCode.isNotEmpty && rail.isNotEmpty) {
        final rawPurpose = rs['purposeCodes'] ?? ch['purposeCodes'];
        final purposeCodes = extractStringList(rawPurpose);
        withdrawals.add(
          WithdrawalChannel(
            rail: rail,
            currency: currencyCode,
            schemas: allSchemas,
            purposeCodes: purposeCodes,
          ),
        );
        continue;
      }

      if (type != 'static_deposit') continue;

      final schemas = allSchemas.where((s) => s.startsWith('bank_')).toList();
      if (currencyCode.isEmpty || schemas.isEmpty) continue;

      final endorsements = extractStringList(ch['endorsementsRequired']);

      for (final bankSchema in schemas) {
        final key = '$bankSchema:$currencyCode';
        final existing = byKey[key];
        if (existing != null) {
          for (final e in endorsements) {
            if (!existing.endorsementsRequired.contains(e)) {
              existing.endorsementsRequired.add(e);
            }
          }
          continue;
        }
        byKey[key] = AvailableBankChannel(
          schemaIn: bankSchema,
          currencyIn: currencyCode,
          currencyOut: defaultStable,
          rail: rail,
          endorsementsRequired: [...endorsements],
        );
      }
    }

    final result = byKey.values.toList();
    result.sort((a, b) {
      final ia = priority.indexOf(a.currencyIn);
      final ib = priority.indexOf(b.currencyIn);
      if (ia != -1 && ib != -1) return ia.compareTo(ib);
      if (ia != -1) return -1;
      if (ib != -1) return 1;
      return a.currencyIn.compareTo(b.currencyIn);
    });
    return (bankChannels: result, withdrawalChannels: withdrawals);
  }

  Future<List<AvailableBankChannel>> getAvailableBankChannels({
    String? accountType,
    bool onlyAvailable = false,
    String? preferredCurrency,
  }) async {
    final bundle = await getChannelsBundle(
      accountType: accountType,
      onlyAvailable: onlyAvailable,
      preferredCurrency: preferredCurrency,
    );
    return bundle.bankChannels;
  }

  Future<List<Map<String, String>>> getMetaInstitutions(
    String country,
    String schema,
  ) async {
    final res = await _client.request(
      '/api/meta/institutions/${Uri.encodeComponent(country.toUpperCase())}/${Uri.encodeComponent(schema)}',
    );
    return _extractList(res, ['institutions', 'items', 'data'])
        .map((obj) {
          final value = (obj['code'] ?? obj['id'] ?? obj['institutionId'] ?? '')
              .toString()
              .trim();
          final label = (obj['name'] ?? obj['label'] ?? value)
              .toString()
              .trim();
          return value.isNotEmpty ? {'value': value, 'label': label} : null;
        })
        .whereType<Map<String, String>>()
        .toList();
  }

  // ---------- Onboarding & Compliance ----------

  Future<OnboardingStatus> getOnboardingStatus({bool sync = false}) async {
    final res = await _client.request('/api/onboarding/status?sync=$sync');
    return OnboardingStatus.fromJson(res as Map<String, dynamic>);
  }

  Future<OnboardingAccountResponse> createOnboardingAccount({
    required String type,
    required String name,
    required String country,
    required String category,
  }) async {
    final res = await _client.request(
      '/api/onboarding/account',
      method: 'POST',
      data: {
        'type': type,
        'name': name,
        'country': country,
        'category': category,
      },
    );
    return OnboardingAccountResponse.fromJson(res as Map<String, dynamic>);
  }

  Future<String?> getTosLink() async {
    final res = await _client.request(
      '/api/onboarding/tos/link',
      method: 'POST',
      data: const <String, dynamic>{},
    );
    return (res as Map<String, dynamic>)['tos_url'] as String?;
  }

  Future<String?> getKycLink({bool force = false}) async {
    final res = await _client.request(
      '/api/onboarding/kyc/link',
      method: 'POST',
      data: {'force': force},
    );
    return (res as Map<String, dynamic>)['kyc_url'] as String?;
  }

  Future<ComplianceTasksResponse> getComplianceTasks({
    bool sync = false,
  }) async {
    final res = await _client.request('/api/compliance/tasks?sync=$sync');
    return ComplianceTasksResponse.fromJson(res as Map<String, dynamic>);
  }

  Future<String?> getSubmissionLink(String submissionId) async {
    final res = await _client.request(
      '/api/compliance/submissions/${Uri.encodeComponent(submissionId)}/link',
      method: 'POST',
      data: const <String, dynamic>{},
    );
    return (res as Map<String, dynamic>)['url'] as String?;
  }

  Future<String?> getRfiLink(String rfiId) async {
    final res = await _client.request(
      '/api/compliance/rfi/${Uri.encodeComponent(rfiId)}/link',
      method: 'POST',
      data: const <String, dynamic>{},
    );
    return (res as Map<String, dynamic>)['url'] as String?;
  }

  Future<void> requestEndorsement(String code) async {
    await _client.request(
      '/api/compliance/endorsements/${Uri.encodeComponent(code)}',
      method: 'POST',
      data: const <String, dynamic>{},
    );
  }

  // ---------- Wallets ----------

  Future<List<WalletRow>> listWallets({bool sync = false}) async {
    final res = await _client.request('/api/wallets?sync=$sync');
    return _extractList(res, ['wallets']).map(WalletRow.fromJson).toList();
  }

  Future<WalletRow> createVaultWallet() async {
    final res = await _client.request(
      '/api/wallets/vault',
      method: 'POST',
      data: const <String, dynamic>{},
    );
    return WalletRow.fromJson(res as Map<String, dynamic>);
  }

  Future<WalletRow> linkExternalWallet({
    required String address,
    String networkFamily = 'evm',
    bool setPrimary = false,
  }) async {
    final res = await _client.request(
      '/api/wallets/external',
      method: 'POST',
      data: {
        'address': address,
        'network_family': networkFamily,
        'set_primary': setPrimary,
      },
    );
    return WalletRow.fromJson(res as Map<String, dynamic>);
  }

  Future<dynamic> getWalletBalance(String walletId) async {
    return _client.request(
      '/api/wallets/${Uri.encodeComponent(walletId)}/balance',
    );
  }

  // ---------- Virtual Accounts ----------

  Future<List<VirtualAccountRow>> listVirtualAccounts({
    bool sync = false,
  }) async {
    final res = await _client.request('/api/virtual-accounts?sync=$sync');
    return _extractList(res, [
      'accounts',
    ]).map(VirtualAccountRow.fromJson).toList();
  }

  Future<VirtualAccountRow> createVirtualAccount({
    required String walletId,
    required String schemaIn,
    required String currencyIn,
    String? currencyOut,
    String? railOut,
  }) async {
    final res = await _client.request(
      '/api/virtual-accounts',
      method: 'POST',
      data: {
        'wallet_id': walletId,
        'schema_in': schemaIn,
        'currency_in': currencyIn,
        'currency_out': ?currencyOut,
        'rail_out': ?railOut,
      },
    );
    return VirtualAccountRow.fromJson(res as Map<String, dynamic>);
  }

  Future<List<Map<String, dynamic>>> getVirtualAccountMicroDeposits(
    String accountId,
  ) async {
    final res = await _client.request(
      '/api/virtual-accounts/${Uri.encodeComponent(accountId)}/micro-deposits',
    );
    return _extractList(res, ['items', 'transactions']);
  }

  // ---------- Recipients ----------

  Future<List<RecipientRow>> listRecipients({bool sync = false}) async {
    final res = await _client.request('/api/recipients?sync=$sync');
    return _extractList(res, [
      'recipients',
    ]).map(RecipientRow.fromJson).toList();
  }

  Future<RecipientRow> createRecipient({
    required String name,
    bool isExternal = true,
    required Map<String, dynamic> details,
  }) async {
    final res = await _client.request(
      '/api/recipients',
      method: 'POST',
      data: {'name': name, 'is_external': isExternal, 'details': details},
    );
    return RecipientRow.fromJson(res as Map<String, dynamic>);
  }

  Future<void> deleteRecipient(String recipientId) async {
    await _client.request(
      '/api/recipients/${Uri.encodeComponent(recipientId)}',
      method: 'DELETE',
    );
  }

  // ---------- Transfers & FX ----------

  Future<List<TransferRow>> listTransfers({bool sync = false}) async {
    final res = await _client.request('/api/transfers?sync=$sync');
    return _extractList(res, ['transfers']).map(TransferRow.fromJson).toList();
  }

  Future<TransferRow> getTransfer(String transferId, {bool sync = true}) async {
    final res = await _client.request(
      '/api/transfers/${Uri.encodeComponent(transferId)}?sync=$sync',
    );
    return TransferRow.fromJson(res as Map<String, dynamic>);
  }

  Future<Map<String, dynamic>> estimateTransfer({
    required String sourceRail,
    required String sourceCurrency,
    required String sourceAmount,
    required String destRail,
    required String destCurrency,
  }) async {
    final res = await _client.request(
      '/api/transfers/estimate',
      method: 'POST',
      data: {
        'source': {
          'rail': sourceRail,
          'currency': sourceCurrency,
          'amount': sourceAmount,
        },
        'destination': {'rail': destRail, 'currency': destCurrency},
      },
    );
    return res is Map<String, dynamic> ? res : const {};
  }

  Future<Map<String, dynamic>> getFxQuote({
    required String currencyIn,
    required String currencyOut,
    String? amountIn,
    String? amountOut,
  }) async {
    final res = await _client.request(
      '/api/fx/quote',
      method: 'POST',
      auth: false,
      data: {
        'currency_in': currencyIn,
        'currency_out': currencyOut,
        'amount_in': ?amountIn,
        'amount_out': ?amountOut,
      },
    );
    return res is Map<String, dynamic> ? res : const {};
  }

  Future<Map<String, dynamic>> quoteTransfer({
    required String sourceRail,
    required String sourceCurrency,
    required String sourceAmount,
    required String destRail,
    required String destCurrency,
  }) async {
    final res = await _client.request(
      '/api/transfers/quote',
      method: 'POST',
      data: {
        'source': {
          'rail': sourceRail,
          'currency': sourceCurrency,
          'amount': sourceAmount,
        },
        'destination': {'rail': destRail, 'currency': destCurrency},
      },
    );
    return res is Map<String, dynamic> ? res : const {};
  }

  Future<Map<String, dynamic>> createTransfer({
    required String quoteToken,
    required String recipientId,
    String? sourceWalletId,
    String? memo,
    String? purposeCode,
    required String externalId,
  }) async {
    final res = await _client.request(
      '/api/transfers',
      method: 'POST',
      data: {
        'quote_token': quoteToken,
        'recipient_id': recipientId,
        'source_wallet_id': ?sourceWalletId,
        if (memo != null && memo.isNotEmpty) 'memo': memo,
        if (purposeCode != null && purposeCode.isNotEmpty)
          'purpose_code': purposeCode,
        'external_id': externalId,
      },
    );
    return res is Map<String, dynamic> ? res : const {};
  }

  // ---------- Helpers ----------

  /// Safely extracts non-empty strings from a JSON list or map keys.
  /// Prevents `_JsonMap is not a subtype of List<dynamic>?` crashes on Due payloads.
  static List<String> extractStringList(dynamic raw) {
    if (raw is List) {
      return raw
          .map((e) => e.toString().trim())
          .where((e) => e.isNotEmpty)
          .toList();
    }
    if (raw is Map) {
      return raw.keys
          .map((e) => e.toString().trim())
          .where((e) => e.isNotEmpty)
          .toList();
    }
    return const [];
  }

  List<Map<String, dynamic>> _extractList(dynamic raw, List<String> keys) {
    if (raw is List) {
      return raw
          .whereType<Map>()
          .map((e) => Map<String, dynamic>.from(e))
          .toList();
    }
    if (raw is Map) {
      for (final k in keys) {
        final v = raw[k];
        if (v is List) {
          return v
              .whereType<Map>()
              .map((e) => Map<String, dynamic>.from(e))
              .toList();
        }
      }
    }
    return const [];
  }

  String _formatCode(String code) {
    return code
        .replaceAll('_', ' ')
        .split(' ')
        .where((w) => w.isNotEmpty)
        .map((w) => '${w[0].toUpperCase()}${w.substring(1)}')
        .join(' ');
  }
}
