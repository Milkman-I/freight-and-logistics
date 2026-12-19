class WalletRow {
  const WalletRow({
    required this.id,
    required this.userId,
    required this.kind,
    this.dueWalletId,
    required this.address,
    required this.networkFamily,
    required this.isPrimary,
    required this.createdAt,
  });

  final String id;
  final String userId;
  final String kind;
  final String? dueWalletId;
  final String address;
  final String networkFamily;
  final bool isPrimary;
  final String createdAt;

  factory WalletRow.fromJson(Map<String, dynamic> json) {
    return WalletRow(
      id: (json['id'] ?? '').toString(),
      userId: (json['user_id'] ?? '').toString(),
      kind: (json['kind'] ?? 'due_vault').toString(),
      dueWalletId: json['due_wallet_id'] as String?,
      address: (json['address'] ?? '').toString(),
      networkFamily: (json['network_family'] ?? 'evm').toString(),
      isPrimary: json['is_primary'] == true,
      createdAt: (json['created_at'] ?? '').toString(),
    );
  }
}

class AvailableBankChannel {
  const AvailableBankChannel({
    required this.schemaIn,
    required this.currencyIn,
    required this.currencyOut,
    required this.rail,
    required this.endorsementsRequired,
  });

  final String schemaIn;
  final String currencyIn;
  final String currencyOut;
  final String rail;
  final List<String> endorsementsRequired;
}

class WithdrawalChannel {
  const WithdrawalChannel({
    required this.rail,
    required this.currency,
    required this.schemas,
    required this.purposeCodes,
  });

  final String rail;
  final String currency;
  final List<String> schemas;
  final List<String> purposeCodes;
}

/// Extracts per-currency numeric balances from Due's `/v1/wallets/{id}/balance`
/// response. Safely handles dynamic web `_JsonMap`s, top-level lists, wrapped
/// `balances`/`items`/`tokens`/`data` lists or maps, direct currency maps, and
/// scalar `total_usd` / `usd_value` / `balance` fields.
Map<String, double> parseWalletBalances(dynamic raw) {
  final result = <String, double>{};

  void addAmount(String currency, dynamic rawVal) {
    final val = double.tryParse(rawVal?.toString().trim() ?? '');
    if (val != null && val.isFinite && val != 0) {
      final key = currency.trim().toUpperCase();
      if (key.isNotEmpty) {
        result[key] = (result[key] ?? 0) + val;
      }
    }
  }

  void parseEntries(List<dynamic> entries) {
    for (final item in entries) {
      if (item is! Map) continue;
      final currency =
          (item['token'] ?? item['currency'] ?? item['symbol'] ?? 'USD')
              .toString();
      final rawVal =
          item['usd_value'] ??
          item['usdValue'] ??
          item['balance'] ??
          item['amount'] ??
          item['available'] ??
          item['value'] ??
          '0';
      addAmount(currency, rawVal);
    }
  }

  if (raw is List) {
    parseEntries(raw);
    return result;
  }

  if (raw is Map) {
    for (final key in const ['balances', 'items', 'tokens', 'data']) {
      final nested = raw[key];
      if (nested is List) {
        parseEntries(nested);
        return result;
      }
      if (nested is Map) {
        for (final e in nested.entries) {
          final v = e.value;
          if (v is Map) {
            addAmount(
              e.key.toString(),
              v['usd_value'] ??
                  v['usdValue'] ??
                  v['balance'] ??
                  v['amount'] ??
                  v['available'] ??
                  v['value'],
            );
          } else {
            addAmount(e.key.toString(), v);
          }
        }
        return result;
      }
    }

    // Scalar summary fallback
    for (final key in const [
      'total_usd',
      'totalUsd',
      'usd_value',
      'usdValue',
      'balance',
      'amount',
    ]) {
      if (raw[key] != null) {
        addAmount(
          (raw['currency'] ?? raw['token'] ?? 'USD').toString(),
          raw[key],
        );
        return result;
      }
    }

    // Direct currency->amount map (e.g. {"USDC": "250.00", "USDT": 100})
    for (final e in raw.entries) {
      final k = e.key.toString();
      if (k.length >= 3 && k.length <= 6 && k == k.toUpperCase()) {
        addAmount(k, e.value);
      }
    }
  }

  return result;
}

/// Sums numeric balances from Due's `/v1/wallets/{id}/balance` response.
double parseWalletBalanceUsd(dynamic raw) {
  final balances = parseWalletBalances(raw);
  var total = 0.0;
  for (final v in balances.values) {
    total += v;
  }
  return total;
}

class VirtualAccountRow {
  const VirtualAccountRow({
    required this.id,
    required this.userId,
    this.walletId,
    this.dueVaId,
    required this.dueVaKey,
    required this.schemaIn,
    required this.currencyIn,
    required this.railOut,
    required this.currencyOut,
    this.reference,
    this.routingNumber,
    this.accountNumber,
    this.iban,
    this.bankName,
    this.beneficiaryName,
    this.details,
    required this.isNamed,
    required this.status,
    required this.createdAt,
  });

  final String id;
  final String userId;
  final String? walletId;
  final String? dueVaId;
  final String dueVaKey;
  final String schemaIn;
  final String currencyIn;
  final String railOut;
  final String currencyOut;
  final String? reference;
  final String? routingNumber;
  final String? accountNumber;
  final String? iban;
  final String? bankName;
  final String? beneficiaryName;
  final Map<String, dynamic>? details;
  final bool isNamed;
  final String status;
  final String createdAt;

  factory VirtualAccountRow.fromJson(Map<String, dynamic> json) {
    return VirtualAccountRow(
      id: (json['id'] ?? '').toString(),
      userId: (json['user_id'] ?? '').toString(),
      walletId: json['wallet_id']?.toString(),
      dueVaId: json['due_va_id']?.toString(),
      dueVaKey: (json['due_va_key'] ?? '').toString(),
      schemaIn: (json['schema_in'] ?? '').toString(),
      currencyIn: (json['currency_in'] ?? '').toString(),
      railOut: (json['rail_out'] ?? '').toString(),
      currencyOut: (json['currency_out'] ?? '').toString(),
      reference: json['reference']?.toString(),
      routingNumber: json['routing_number']?.toString(),
      accountNumber: json['account_number']?.toString(),
      iban: json['iban']?.toString(),
      bankName: json['bank_name']?.toString(),
      beneficiaryName: json['beneficiary_name']?.toString(),
      details: json['details'] is Map
          ? Map<String, dynamic>.from(json['details'] as Map)
          : null,
      isNamed: json['is_named'] == true,
      status: (json['status'] ?? 'pending').toString(),
      createdAt: (json['created_at'] ?? '').toString(),
    );
  }
}

class RecipientRow {
  const RecipientRow({
    required this.id,
    required this.userId,
    required this.dueRecipientId,
    required this.label,
    required this.schema,
    required this.isExternal,
    required this.isActive,
    required this.details,
    required this.createdAt,
  });

  final String id;
  final String userId;
  final String dueRecipientId;
  final String label;
  final String schema;
  final bool isExternal;
  final bool isActive;
  final Map<String, dynamic> details;
  final String createdAt;

  factory RecipientRow.fromJson(Map<String, dynamic> json) {
    return RecipientRow(
      id: (json['id'] ?? '').toString(),
      userId: (json['user_id'] ?? '').toString(),
      dueRecipientId: (json['due_recipient_id'] ?? '').toString(),
      label: (json['label'] ?? '').toString(),
      schema: (json['schema'] ?? '').toString(),
      isExternal: json['is_external'] == true,
      isActive: json['is_active'] != false,
      details: json['details'] is Map
          ? Map<String, dynamic>.from(json['details'] as Map)
          : const {},
      createdAt: (json['created_at'] ?? '').toString(),
    );
  }
}

class TransferRow {
  const TransferRow({
    required this.id,
    required this.userId,
    this.walletId,
    this.recipientId,
    required this.dueTransferId,
    this.externalId,
    required this.direction,
    required this.amount,
    required this.currency,
    this.sourceCurrency,
    this.destinationCurrency,
    this.rail,
    required this.status,
    this.fxRate,
    required this.fee,
    required this.appFee,
    this.usdEquivalent,
    required this.description,
    required this.counterparty,
    required this.category,
    required this.createdAt,
  });

  final String id;
  final String userId;
  final String? walletId;
  final String? recipientId;
  final String dueTransferId;
  final String? externalId;
  final String direction;
  final double amount;
  final String currency;
  final String? sourceCurrency;
  final String? destinationCurrency;
  final String? rail;
  final String status;
  final double? fxRate;
  final double fee;
  final double appFee;
  final double? usdEquivalent;
  final String description;
  final String counterparty;
  final String category;
  final String createdAt;

  factory TransferRow.fromJson(Map<String, dynamic> json) {
    double toDouble(dynamic v) => double.tryParse(v?.toString() ?? '') ?? 0;
    double? toNullableDouble(dynamic v) =>
        v == null ? null : double.tryParse(v.toString());

    return TransferRow(
      id: (json['id'] ?? '').toString(),
      userId: (json['user_id'] ?? '').toString(),
      walletId: json['wallet_id']?.toString(),
      recipientId: json['recipient_id']?.toString(),
      dueTransferId: (json['due_transfer_id'] ?? '').toString(),
      externalId: json['external_id']?.toString(),
      direction: (json['direction'] ?? 'out').toString(),
      amount: toDouble(json['amount']),
      currency: (json['currency'] ?? 'USD').toString(),
      sourceCurrency: json['source_currency']?.toString(),
      destinationCurrency: json['destination_currency']?.toString(),
      rail: json['rail']?.toString(),
      status: (json['status'] ?? 'pending').toString(),
      fxRate: toNullableDouble(json['fx_rate']),
      fee: toDouble(json['fee']),
      appFee: toDouble(json['app_fee']),
      usdEquivalent: toNullableDouble(json['usd_equivalent']),
      description: (json['description'] ?? '').toString(),
      counterparty: (json['counterparty'] ?? '').toString(),
      category: (json['category'] ?? '').toString(),
      createdAt: (json['created_at'] ?? '').toString(),
    );
  }
}

class RuntimeConfig {
  const RuntimeConfig({
    required this.defaultSettlementRail,
    this.defaultSettlementCurrency,
    required this.isSandbox,
    required this.enableSandboxTools,
  });

  final String defaultSettlementRail;
  final String? defaultSettlementCurrency;
  final bool isSandbox;
  final bool enableSandboxTools;

  String get effectiveSettlementCurrency {
    final c = defaultSettlementCurrency?.trim().toUpperCase();
    if (c != null && c.isNotEmpty) return c;
    return isSandbox ? 'USDC' : 'USDT';
  }

  factory RuntimeConfig.fromJson(Map<String, dynamic> json) {
    final isSandbox = json['is_sandbox'] == true;
    final rail = json['default_settlement_rail']?.toString().trim();
    return RuntimeConfig(
      defaultSettlementRail: (rail != null && rail.isNotEmpty)
          ? rail
          : (isSandbox ? 'base-sepolia' : 'bnb'),
      defaultSettlementCurrency: json['default_settlement_currency']
          ?.toString(),
      isSandbox: isSandbox,
      enableSandboxTools: json['enable_sandbox_tools'] == true,
    );
  }
}
