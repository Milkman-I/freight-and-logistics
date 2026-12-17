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
      walletId: json['wallet_id'] as String?,
      dueVaId: json['due_va_id'] as String?,
      dueVaKey: (json['due_va_key'] ?? '').toString(),
      schemaIn: (json['schema_in'] ?? '').toString(),
      currencyIn: (json['currency_in'] ?? '').toString(),
      railOut: (json['rail_out'] ?? '').toString(),
      currencyOut: (json['currency_out'] ?? '').toString(),
      reference: json['reference'] as String?,
      routingNumber: json['routing_number'] as String?,
      accountNumber: json['account_number'] as String?,
      iban: json['iban'] as String?,
      bankName: json['bank_name'] as String?,
      beneficiaryName: json['beneficiary_name'] as String?,
      details: json['details'] is Map<String, dynamic>
          ? json['details'] as Map<String, dynamic>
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
      details: json['details'] is Map<String, dynamic>
          ? json['details'] as Map<String, dynamic>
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
      walletId: json['wallet_id'] as String?,
      recipientId: json['recipient_id'] as String?,
      dueTransferId: (json['due_transfer_id'] ?? '').toString(),
      externalId: json['external_id'] as String?,
      direction: (json['direction'] ?? 'out').toString(),
      amount: toDouble(json['amount']),
      currency: (json['currency'] ?? 'USD').toString(),
      sourceCurrency: json['source_currency'] as String?,
      destinationCurrency: json['destination_currency'] as String?,
      rail: json['rail'] as String?,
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
    required this.isSandbox,
    required this.enableSandboxTools,
  });

  final String defaultSettlementRail;
  final bool isSandbox;
  final bool enableSandboxTools;

  factory RuntimeConfig.fromJson(Map<String, dynamic> json) {
    return RuntimeConfig(
      defaultSettlementRail:
          (json['default_settlement_rail'] ?? 'bsc').toString(),
      isSandbox: json['is_sandbox'] == true,
      enableSandboxTools: json['enable_sandbox_tools'] == true,
    );
  }
}
