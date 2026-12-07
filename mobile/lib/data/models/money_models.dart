class MetaCountry {
  const MetaCountry({
    required this.code,
    required this.name,
    this.currency,
    this.isSupported = true,
  });

  final String code;
  final String name;
  final String? currency;
  final bool isSupported;

  factory MetaCountry.fromJson(Map<String, dynamic> json) {
    return MetaCountry(
      code: (json['code'] as String? ?? '').trim(),
      name: (json['name'] as String? ?? '').trim(),
      currency: json['currency'] as String?,
      isSupported: json['isSupported'] as bool? ?? true,
    );
  }

  Map<String, dynamic> toJson() => {
    'code': code,
    'name': name,
    if (currency != null) 'currency': currency,
    'isSupported': isSupported,
  };
}

class MetaCategory {
  const MetaCategory({
    required this.code,
    required this.name,
    this.accountType,
    this.active = true,
  });

  final String code;
  final String name;
  final String? accountType;
  final bool active;

  factory MetaCategory.fromJson(Map<String, dynamic> json) {
    return MetaCategory(
      code: (json['code'] as String? ?? '').trim(),
      name: (json['name'] as String? ?? '').trim(),
      accountType: json['accountType'] as String?,
      active: json['active'] as bool? ?? true,
    );
  }

  Map<String, dynamic> toJson() => {
    'code': code,
    'name': name,
    if (accountType != null) 'accountType': accountType,
    'active': active,
  };
}

class OnboardingStatus {
  const OnboardingStatus({
    required this.dueAccountId,
    required this.accountType,
    required this.country,
    required this.category,
    required this.kycStatus,
    required this.tosStatus,
    required this.tosUrl,
    required this.openTasksCount,
  });

  final String? dueAccountId;
  final String? accountType;
  final String? country;
  final String? category;
  final String kycStatus;
  final String tosStatus;
  final String? tosUrl;
  final int openTasksCount;

  bool get hasAccount => dueAccountId != null && dueAccountId!.isNotEmpty;

  factory OnboardingStatus.fromJson(Map<String, dynamic> json) {
    return OnboardingStatus(
      dueAccountId: json['due_account_id'] as String?,
      accountType: json['account_type'] as String?,
      country: json['country'] as String?,
      category: json['category'] as String?,
      kycStatus: json['kyc_status'] as String? ?? 'not_started',
      tosStatus: json['tos_status'] as String? ?? 'pending',
      tosUrl: json['tos_url'] as String?,
      openTasksCount: (json['open_tasks_count'] as num?)?.toInt() ?? 0,
    );
  }

  Map<String, dynamic> toJson() => {
    'due_account_id': dueAccountId,
    'account_type': accountType,
    'country': country,
    'category': category,
    'kyc_status': kycStatus,
    'tos_status': tosStatus,
    'tos_url': tosUrl,
    'open_tasks_count': openTasksCount,
  };
}

class ComplianceTask {
  const ComplianceTask({
    required this.submissionId,
    required this.kind,
    required this.status,
    this.informationRequestId,
    this.presetCode,
    this.subjectKind,
    this.isVideoId = false,
  });

  final String submissionId;
  final String? informationRequestId;
  final String kind;
  final String? presetCode;
  final String? subjectKind;
  final bool isVideoId;
  final String status;

  factory ComplianceTask.fromJson(Map<String, dynamic> json) {
    return ComplianceTask(
      submissionId: json['submission_id'] as String? ?? '',
      informationRequestId: json['information_request_id'] as String?,
      kind: json['kind'] as String? ?? 'kyc',
      presetCode: json['preset_code'] as String?,
      subjectKind: json['subject_kind'] as String?,
      isVideoId: json['is_video_id'] as bool? ?? false,
      status: json['status'] as String? ?? 'pending',
    );
  }
}

class EndorsementSummary {
  const EndorsementSummary({required this.code, required this.status});

  final String code;
  final String status;

  factory EndorsementSummary.fromJson(Map<String, dynamic> json) {
    return EndorsementSummary(
      code: json['code'] as String? ?? '',
      status: json['status'] as String? ?? 'pending',
    );
  }
}

class ComplianceTasksResponse {
  const ComplianceTasksResponse({required this.tasks, required this.endorsements});

  final List<ComplianceTask> tasks;
  final List<EndorsementSummary> endorsements;

  factory ComplianceTasksResponse.fromJson(Map<String, dynamic> json) {
    final rawTasks = (json['tasks'] as List<dynamic>? ?? const [])
        .whereType<Map<String, dynamic>>()
        .map(ComplianceTask.fromJson)
        .toList();
    final rawEndorsements = (json['endorsements'] as List<dynamic>? ?? const [])
        .whereType<Map<String, dynamic>>()
        .map(EndorsementSummary.fromJson)
        .toList();
    return ComplianceTasksResponse(tasks: rawTasks, endorsements: rawEndorsements);
  }
}

class WalletModel {
  const WalletModel({
    required this.id,
    required this.userId,
    required this.kind,
    required this.address,
    required this.networkFamily,
    required this.isPrimary,
    this.dueWalletId,
    this.createdAt = '',
  });

  final String id;
  final String userId;
  final String kind;
  final String? dueWalletId;
  final String address;
  final String networkFamily;
  final bool isPrimary;
  final String createdAt;

  String get shortAddress {
    if (address.length <= 12) return address;
    return '${address.substring(0, 6)}…${address.substring(address.length - 4)}';
  }

  factory WalletModel.fromJson(Map<String, dynamic> json) {
    return WalletModel(
      id: json['id'] as String? ?? '',
      userId: json['user_id'] as String? ?? '',
      kind: json['kind'] as String? ?? 'due_vault',
      dueWalletId: json['due_wallet_id'] as String?,
      address: json['address'] as String? ?? '',
      networkFamily: json['network_family'] as String? ?? 'evm',
      isPrimary: json['is_primary'] as bool? ?? false,
      createdAt: json['created_at'] as String? ?? '',
    );
  }

  Map<String, dynamic> toJson() => {
    'id': id,
    'user_id': userId,
    'kind': kind,
    'due_wallet_id': dueWalletId,
    'address': address,
    'network_family': networkFamily,
    'is_primary': isPrimary,
    'created_at': createdAt,
  };
}

class WalletBalance {
  const WalletBalance({required this.usdMajor, required this.raw});

  final double usdMajor;
  final Map<String, dynamic> raw;

  factory WalletBalance.fromJson(Map<String, dynamic> json) {
    double totalUsd = 0;
    final directUsd = json['usd_equivalent'];
    if (directUsd is num) {
      totalUsd = directUsd.toDouble();
    } else if (json['balances'] is List) {
      for (final item in json['balances'] as List<dynamic>) {
        if (item is Map<String, dynamic>) {
          final usd = item['usd_equivalent'] ?? item['amount_usd'];
          if (usd is num) {
            totalUsd += usd.toDouble();
          } else {
            final amt = item['amount'];
            final cur = (item['currency'] as String? ?? '').toUpperCase();
            if (amt is String) {
              final parsed = double.tryParse(amt) ?? 0;
              if (cur == 'USD' || cur == 'USDC') totalUsd += parsed;
            }
          }
        }
      }
    }
    return WalletBalance(usdMajor: totalUsd, raw: json);
  }
}

class VirtualAccountModel {
  const VirtualAccountModel({
    required this.id,
    required this.userId,
    required this.schemaIn,
    required this.currencyIn,
    required this.railOut,
    required this.currencyOut,
    required this.isNamed,
    required this.status,
    this.routingNumber,
    this.accountNumber,
    this.iban,
    this.bankName,
    this.beneficiaryName,
    this.createdAt = '',
  });

  final String id;
  final String userId;
  final String schemaIn;
  final String currencyIn;
  final String railOut;
  final String currencyOut;
  final String? routingNumber;
  final String? accountNumber;
  final String? iban;
  final String? bankName;
  final String? beneficiaryName;
  final bool isNamed;
  final String status;
  final String createdAt;

  String get displayIdentifier {
    if (iban != null && iban!.isNotEmpty) return iban!;
    if (accountNumber != null && accountNumber!.isNotEmpty) return accountNumber!;
    return schemaIn.toUpperCase();
  }

  factory VirtualAccountModel.fromJson(Map<String, dynamic> json) {
    return VirtualAccountModel(
      id: json['id'] as String? ?? '',
      userId: json['user_id'] as String? ?? '',
      schemaIn: json['schema_in'] as String? ?? '',
      currencyIn: json['currency_in'] as String? ?? 'USD',
      railOut: json['rail_out'] as String? ?? 'base',
      currencyOut: json['currency_out'] as String? ?? 'USDC',
      routingNumber: json['routing_number'] as String?,
      accountNumber: json['account_number'] as String?,
      iban: json['iban'] as String?,
      bankName: json['bank_name'] as String?,
      beneficiaryName: json['beneficiary_name'] as String?,
      isNamed: json['is_named'] as bool? ?? false,
      status: json['status'] as String? ?? 'pending',
      createdAt: json['created_at'] as String? ?? '',
    );
  }

  Map<String, dynamic> toJson() => {
    'id': id,
    'user_id': userId,
    'schema_in': schemaIn,
    'currency_in': currencyIn,
    'rail_out': railOut,
    'currency_out': currencyOut,
    'routing_number': routingNumber,
    'account_number': accountNumber,
    'iban': iban,
    'bank_name': bankName,
    'beneficiary_name': beneficiaryName,
    'is_named': isNamed,
    'status': status,
    'created_at': createdAt,
  };
}

class RecipientModel {
  const RecipientModel({
    required this.id,
    required this.dueRecipientId,
    required this.label,
    required this.schema,
    required this.isExternal,
    required this.isActive,
    required this.details,
  });

  final String id;
  final String dueRecipientId;
  final String label;
  final String schema;
  final bool isExternal;
  final bool isActive;
  final Map<String, dynamic> details;

  factory RecipientModel.fromJson(Map<String, dynamic> json) {
    return RecipientModel(
      id: json['id'] as String? ?? '',
      dueRecipientId: json['due_recipient_id'] as String? ?? '',
      label: json['label'] as String? ?? 'Recipient',
      schema: json['schema'] as String? ?? '',
      isExternal: json['is_external'] as bool? ?? false,
      isActive: json['is_active'] as bool? ?? true,
      details: (json['details'] as Map<String, dynamic>?) ?? const {},
    );
  }

  Map<String, dynamic> toJson() => {
    'id': id,
    'due_recipient_id': dueRecipientId,
    'label': label,
    'schema': schema,
    'is_external': isExternal,
    'is_active': isActive,
    'details': details,
  };
}

class TransferModel {
  const TransferModel({
    required this.id,
    required this.dueTransferId,
    required this.direction,
    required this.amountMinor,
    required this.currency,
    required this.status,
    required this.feeMinor,
    required this.description,
    required this.counterparty,
    required this.category,
    required this.createdAt,
    this.rail,
    this.sourceCurrency,
    this.destinationCurrency,
    this.usdEquivalentMinor,
  });

  final String id;
  final String dueTransferId;
  final String direction;
  final int amountMinor;
  final String currency;
  final String? sourceCurrency;
  final String? destinationCurrency;
  final String? rail;
  final String status;
  final int feeMinor;
  final int? usdEquivalentMinor;
  final String description;
  final String counterparty;
  final String category;
  final String createdAt;

  bool get isIncoming => direction == 'in';

  double get amountMajor {
    final cur = currency.toUpperCase();
    if (cur == 'JPY' || cur == 'KRW') return amountMinor.toDouble();
    return amountMinor / 100.0;
  }

  factory TransferModel.fromJson(Map<String, dynamic> json) {
    return TransferModel(
      id: json['id'] as String? ?? '',
      dueTransferId: json['due_transfer_id'] as String? ?? '',
      direction: json['direction'] as String? ?? 'out',
      amountMinor: (json['amount_minor'] as num?)?.toInt() ?? 0,
      currency: json['currency'] as String? ?? 'USD',
      sourceCurrency: json['source_currency'] as String?,
      destinationCurrency: json['destination_currency'] as String?,
      rail: json['rail'] as String?,
      status: json['status'] as String? ?? 'pending',
      feeMinor: (json['fee_minor'] as num?)?.toInt() ?? 0,
      usdEquivalentMinor: (json['usd_equivalent_minor'] as num?)?.toInt(),
      description: json['description'] as String? ?? '',
      counterparty: json['counterparty'] as String? ?? '',
      category: json['category'] as String? ?? 'transfer',
      createdAt: json['created_at'] as String? ?? '',
    );
  }

  Map<String, dynamic> toJson() => {
    'id': id,
    'due_transfer_id': dueTransferId,
    'direction': direction,
    'amount_minor': amountMinor,
    'currency': currency,
    'source_currency': sourceCurrency,
    'destination_currency': destinationCurrency,
    'rail': rail,
    'status': status,
    'fee_minor': feeMinor,
    'usd_equivalent_minor': usdEquivalentMinor,
    'description': description,
    'counterparty': counterparty,
    'category': category,
    'created_at': createdAt,
  };
}

class FxMarket {
  const FxMarket({
    required this.pair,
    required this.rate,
    required this.markupBps,
    required this.updatedAt,
  });

  final String pair;
  final double rate;
  final int markupBps;
  final String updatedAt;

  factory FxMarket.fromJson(Map<String, dynamic> json) {
    return FxMarket(
      pair: json['pair'] as String? ?? '',
      rate: (json['rate'] as num?)?.toDouble() ?? 0,
      markupBps: (json['markupBps'] as num?)?.toInt() ?? 0,
      updatedAt: json['updatedAt'] as String? ?? '',
    );
  }
}

class FxQuote {
  const FxQuote({
    required this.quoteToken,
    required this.sourceAmount,
    required this.destinationAmount,
    required this.feeAmount,
    required this.fxRate,
  });

  final String quoteToken;
  final String sourceAmount;
  final String destinationAmount;
  final String feeAmount;
  final String fxRate;

  factory FxQuote.fromJson(Map<String, dynamic> json) {
    final src = json['source'] as Map<String, dynamic>? ?? const {};
    final dst = json['destination'] as Map<String, dynamic>? ?? const {};
    final fee = json['fee'] as Map<String, dynamic>? ?? const {};
    return FxQuote(
      quoteToken: json['token'] as String? ?? json['quote_token'] as String? ?? '',
      sourceAmount: (src['amount'] ?? json['source_amount'] ?? '').toString(),
      destinationAmount: (dst['amount'] ?? json['destination_amount'] ?? '').toString(),
      feeAmount: (fee['amount'] ?? json['fee_amount'] ?? '0').toString(),
      fxRate: (json['rate'] ?? json['fx_rate'] ?? '1.0').toString(),
    );
  }
}

class CreateTransferResponse {
  const CreateTransferResponse({required this.transfer, required this.executionMode});

  final TransferModel transfer;
  final String executionMode;

  factory CreateTransferResponse.fromJson(Map<String, dynamic> json) {
    return CreateTransferResponse(
      transfer: TransferModel.fromJson(json['transfer'] as Map<String, dynamic>? ?? const {}),
      executionMode: json['execution_mode'] as String? ?? 'vault_submitted',
    );
  }
}
