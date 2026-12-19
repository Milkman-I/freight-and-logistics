import '../data/models/money_models.dart';

class DepositField {
  const DepositField({
    required this.key,
    required this.label,
    required this.value,
    this.mask = false,
  });

  final String key;
  final String label;
  final String value;
  final bool mask;
}

enum RecipientFieldKey { routing, account, iban, swiftCode, currency }

class RecipientFieldSpec {
  const RecipientFieldSpec({
    required this.key,
    required this.label,
    required this.placeholder,
    this.options,
  });

  final RecipientFieldKey key;
  final String label;
  final String placeholder;
  final List<String>? options;
}

class BankRailDefinition {
  const BankRailDefinition({
    required this.schema,
    required this.aliases,
    required this.currencies,
    required this.symbol,
    required this.shortTitle,
    required this.title,
    required this.railLabel,
    required this.requiresInstitutionLookup,
    this.defaultInstitutionCountry,
    this.institutionCountryOptions = const [],
    required this.needsBeneficiaryAddress,
    required this.recipientFields,
    required this.buildDetails,
  });

  final String schema;
  final List<String> aliases;
  final List<String> currencies;
  final String symbol;
  final String shortTitle;
  final String title;
  final String railLabel;
  final bool requiresInstitutionLookup;
  final String? defaultInstitutionCountry;
  final List<String> institutionCountryOptions;
  final bool needsBeneficiaryAddress;
  final List<RecipientFieldSpec> recipientFields;
  final Map<String, dynamic> Function({
    required String displayName,
    required String accountType,
    required String routing,
    required String account,
    required String iban,
    required String swiftCode,
    required String currency,
    required Map<String, String> beneficiaryAddress,
  })
  buildDetails;

  List<DepositField> extractDepositFields(VirtualAccountRow acc) {
    final details = acc.details ?? const <String, dynamic>{};
    String? pick(List<String> keys) {
      for (final k in keys) {
        final v = details[k]?.toString().trim();
        if (v != null && v.isNotEmpty) return v;
      }
      return null;
    }

    final fields = <DepositField>[];
    final beneficiary =
        acc.beneficiaryName ?? pick(['beneficiaryName', 'accountName']);
    if (beneficiary != null && beneficiary.isNotEmpty) {
      fields.add(
        DepositField(
          key: 'beneficiary',
          label: 'Beneficiary',
          value: beneficiary,
        ),
      );
    }
    final bankName = acc.bankName ?? pick(['bankName', 'institutionName']);
    if (bankName != null && bankName.isNotEmpty) {
      fields.add(
        DepositField(key: 'bankName', label: 'Bank Name', value: bankName),
      );
    }

    final routing =
        acc.routingNumber ??
        pick([
          'routingNumber',
          'bsbCode',
          'bsb',
          'sortCode',
          'swiftCode',
          'bic',
        ]);
    if (routing != null && routing.isNotEmpty) {
      final label = switch (schema) {
        'bank_au' => 'BSB Code',
        'bank_uk' => 'Sort Code',
        'bank_swift' || 'bank_ch' => 'BIC / SWIFT',
        _ => 'Routing Number',
      };
      fields.add(DepositField(key: 'routing', label: label, value: routing));
    }

    final iban = acc.iban ?? pick(['iban']);
    if (iban != null && iban.isNotEmpty) {
      fields.add(
        DepositField(key: 'iban', label: 'IBAN', value: iban, mask: true),
      );
    }

    final account =
        acc.accountNumber ?? pick(['accountNumber', 'clabe', 'pixKey', 'key']);
    if (account != null && account.isNotEmpty) {
      final label = switch (schema) {
        'bank_mexico' => 'CLABE',
        'bank_br_pix' => 'PIX Key',
        'bank_co_breb' => 'Bre-B Key',
        _ => 'Account Number',
      };
      fields.add(
        DepositField(key: 'account', label: label, value: account, mask: true),
      );
    }

    if (acc.reference != null && acc.reference!.isNotEmpty) {
      fields.add(
        DepositField(
          key: 'reference',
          label: 'Reference',
          value: acc.reference!,
        ),
      );
    }

    return fields;
  }
}

class BankRailRegistry {
  BankRailRegistry._();

  static final List<BankRailDefinition> all = [
    BankRailDefinition(
      schema: 'bank_us',
      aliases: const ['us_ach', 'us_wire'],
      currencies: const ['USD'],
      symbol: '\$',
      shortTitle: 'USD Account',
      title: 'US Dollar (ACH / Wire)',
      railLabel: 'ACH / Wire',
      requiresInstitutionLookup: false,
      needsBeneficiaryAddress: true,
      recipientFields: const [
        RecipientFieldSpec(
          key: RecipientFieldKey.routing,
          label: 'Routing Number',
          placeholder: '9-digit ABA routing',
        ),
        RecipientFieldSpec(
          key: RecipientFieldKey.account,
          label: 'Account Number',
          placeholder: 'Checking / Savings number',
        ),
      ],
      buildDetails:
          ({
            required displayName,
            required accountType,
            required routing,
            required account,
            required iban,
            required swiftCode,
            required currency,
            required beneficiaryAddress,
          }) => {
            'schema': 'bank_us',
            'accountType': accountType,
            ..._ownerName(displayName, accountType),
            'routingNumber': routing,
            'accountNumber': account,
            'beneficiaryAddress': beneficiaryAddress,
          },
    ),
    BankRailDefinition(
      schema: 'bank_sepa',
      aliases: const ['sepa'],
      currencies: const ['EUR'],
      symbol: '€',
      shortTitle: 'EUR Account',
      title: 'Euro (SEPA)',
      railLabel: 'SEPA / SEPA Instant',
      requiresInstitutionLookup: false,
      needsBeneficiaryAddress: false,
      recipientFields: const [
        RecipientFieldSpec(
          key: RecipientFieldKey.iban,
          label: 'IBAN',
          placeholder: 'DE89 3704 0044 0532 0130 00',
        ),
      ],
      buildDetails:
          ({
            required displayName,
            required accountType,
            required routing,
            required account,
            required iban,
            required swiftCode,
            required currency,
            required beneficiaryAddress,
          }) => {
            'schema': 'bank_sepa',
            'accountType': accountType,
            ..._ownerName(displayName, accountType),
            'iban': iban.replaceAll(' ', '').toUpperCase(),
          },
    ),
    BankRailDefinition(
      schema: 'bank_uk',
      aliases: const ['fps', 'uk_fps'],
      currencies: const ['GBP'],
      symbol: '£',
      shortTitle: 'GBP Account',
      title: 'British Pound (Faster Payments)',
      railLabel: 'Faster Payments',
      requiresInstitutionLookup: false,
      needsBeneficiaryAddress: false,
      recipientFields: const [
        RecipientFieldSpec(
          key: RecipientFieldKey.routing,
          label: 'Sort Code',
          placeholder: '6-digit sort code (e.g. 200000)',
        ),
        RecipientFieldSpec(
          key: RecipientFieldKey.account,
          label: 'Account Number',
          placeholder: '8-digit UK account',
        ),
      ],
      buildDetails:
          ({
            required displayName,
            required accountType,
            required routing,
            required account,
            required iban,
            required swiftCode,
            required currency,
            required beneficiaryAddress,
          }) => {
            'schema': 'bank_uk',
            'accountType': accountType,
            ..._ownerName(displayName, accountType),
            'sortCode': routing.replaceAll('-', ''),
            'accountNumber': account,
          },
    ),
    BankRailDefinition(
      schema: 'bank_mena',
      aliases: const ['mena'],
      currencies: const ['AED'],
      symbol: 'AED ',
      shortTitle: 'AED Account',
      title: 'UAE Dirham (Local)',
      railLabel: 'UAE Local Rail',
      requiresInstitutionLookup: false,
      needsBeneficiaryAddress: false,
      recipientFields: const [
        RecipientFieldSpec(
          key: RecipientFieldKey.iban,
          label: 'IBAN',
          placeholder: 'AE07 0331 2345 6789 0123 456',
        ),
      ],
      buildDetails:
          ({
            required displayName,
            required accountType,
            required routing,
            required account,
            required iban,
            required swiftCode,
            required currency,
            required beneficiaryAddress,
          }) => {
            'schema': 'bank_mena',
            'accountType': accountType,
            ..._ownerName(displayName, accountType),
            'iban': iban.replaceAll(' ', '').toUpperCase(),
          },
    ),
    BankRailDefinition(
      schema: 'bank_au',
      aliases: const ['au_npp'],
      currencies: const ['AUD'],
      symbol: 'A\$',
      shortTitle: 'AUD Account',
      title: 'Australian Dollar (NPP / BSB)',
      railLabel: 'NPP / BECS',
      requiresInstitutionLookup: false,
      needsBeneficiaryAddress: true,
      recipientFields: const [
        RecipientFieldSpec(
          key: RecipientFieldKey.routing,
          label: 'BSB Code',
          placeholder: '6-digit BSB (e.g. 062000)',
        ),
        RecipientFieldSpec(
          key: RecipientFieldKey.account,
          label: 'Account Number',
          placeholder: 'AU account number',
        ),
      ],
      buildDetails:
          ({
            required displayName,
            required accountType,
            required routing,
            required account,
            required iban,
            required swiftCode,
            required currency,
            required beneficiaryAddress,
          }) => {
            'schema': 'bank_au',
            'accountType': accountType,
            ..._ownerName(displayName, accountType),
            'bsbCode': routing.replaceAll('-', ''),
            'accountNumber': account,
            'beneficiaryAddress': beneficiaryAddress,
          },
    ),
    BankRailDefinition(
      schema: 'bank_mexico',
      aliases: const ['spei'],
      currencies: const ['MXN'],
      symbol: 'MX\$',
      shortTitle: 'MXN Account',
      title: 'Mexican Peso (SPEI)',
      railLabel: 'SPEI',
      requiresInstitutionLookup: false,
      needsBeneficiaryAddress: false,
      recipientFields: const [
        RecipientFieldSpec(
          key: RecipientFieldKey.account,
          label: 'CLABE',
          placeholder: '18-digit CLABE',
        ),
      ],
      buildDetails:
          ({
            required displayName,
            required accountType,
            required routing,
            required account,
            required iban,
            required swiftCode,
            required currency,
            required beneficiaryAddress,
          }) => {
            'schema': 'bank_mexico',
            'accountType': accountType,
            ..._ownerName(displayName, accountType),
            'clabe': account,
          },
    ),
    BankRailDefinition(
      schema: 'bank_br_pix',
      aliases: const ['pix'],
      currencies: const ['BRL'],
      symbol: 'R\$',
      shortTitle: 'BRL Account',
      title: 'Brazilian Real (PIX)',
      railLabel: 'PIX',
      requiresInstitutionLookup: false,
      needsBeneficiaryAddress: false,
      recipientFields: const [
        RecipientFieldSpec(
          key: RecipientFieldKey.account,
          label: 'PIX Key',
          placeholder: 'Email, CPF/CNPJ, phone, or EVP',
        ),
      ],
      buildDetails: ({
        required displayName,
        required accountType,
        required routing,
        required account,
        required iban,
        required swiftCode,
        required currency,
        required beneficiaryAddress,
      }) => {'schema': 'bank_br_pix', 'pixKey': account},
    ),
    BankRailDefinition(
      schema: 'bank_co_breb',
      aliases: const ['breb'],
      currencies: const ['COP'],
      symbol: 'COP ',
      shortTitle: 'COP Account',
      title: 'Colombian Peso (Bre-B)',
      railLabel: 'Bre-B',
      requiresInstitutionLookup: false,
      needsBeneficiaryAddress: false,
      recipientFields: const [
        RecipientFieldSpec(
          key: RecipientFieldKey.account,
          label: 'Bre-B Key',
          placeholder: 'Bre-B key',
        ),
      ],
      buildDetails: ({
        required displayName,
        required accountType,
        required routing,
        required account,
        required iban,
        required swiftCode,
        required currency,
        required beneficiaryAddress,
      }) => {'schema': 'bank_co_breb', 'name': displayName, 'key': account},
    ),
    BankRailDefinition(
      schema: 'bank_africa',
      aliases: const ['africa'],
      currencies: const ['NGN', 'KES', 'GHS', 'ZAR', 'UGX', 'TZS'],
      symbol: '₦',
      shortTitle: 'Africa Rail',
      title: 'Africa Local Payouts',
      railLabel: 'Local Bank / Mobile',
      requiresInstitutionLookup: true,
      defaultInstitutionCountry: 'NG',
      institutionCountryOptions: const [
        'NG',
        'KE',
        'GH',
        'ZA',
        'UG',
        'TZ',
        'SN',
        'CM',
      ],
      needsBeneficiaryAddress: false,
      recipientFields: const [
        RecipientFieldSpec(
          key: RecipientFieldKey.account,
          label: 'Account Number',
          placeholder: '10-digit account number',
        ),
      ],
      buildDetails:
          ({
            required displayName,
            required accountType,
            required routing,
            required account,
            required iban,
            required swiftCode,
            required currency,
            required beneficiaryAddress,
          }) => {
            'schema': 'bank_africa',
            'financialInstitutionId': routing,
            'accountNumber': account,
            'accountName': displayName,
          },
    ),
    BankRailDefinition(
      schema: 'bank_swift',
      aliases: const ['swift'],
      currencies: const ['USD', 'EUR', 'GBP'],
      symbol: '🌐 ',
      shortTitle: 'SWIFT Wire',
      title: 'International SWIFT',
      railLabel: 'SWIFT',
      requiresInstitutionLookup: false,
      needsBeneficiaryAddress: true,
      recipientFields: const [
        RecipientFieldSpec(
          key: RecipientFieldKey.swiftCode,
          label: 'SWIFT / BIC',
          placeholder: '8 or 11 character BIC',
        ),
        RecipientFieldSpec(
          key: RecipientFieldKey.account,
          label: 'Account / IBAN',
          placeholder: 'Account number or IBAN',
        ),
        RecipientFieldSpec(
          key: RecipientFieldKey.currency,
          label: 'Currency',
          placeholder: 'USD',
          options: ['USD', 'EUR', 'GBP'],
        ),
      ],
      buildDetails:
          ({
            required displayName,
            required accountType,
            required routing,
            required account,
            required iban,
            required swiftCode,
            required currency,
            required beneficiaryAddress,
          }) => {
            'schema': 'bank_swift',
            'accountType': accountType,
            ..._ownerName(displayName, accountType),
            'swiftCode': swiftCode.toUpperCase(),
            'accountNumber': account,
            'currency': currency.isEmpty ? 'USD' : currency,
            'beneficiaryAddress': beneficiaryAddress,
          },
    ),
    BankRailDefinition(
      schema: 'bank_ch',
      aliases: const ['ch_sic'],
      currencies: const ['CHF'],
      symbol: 'CHF ',
      shortTitle: 'CHF Account',
      title: 'Swiss Franc (SIC)',
      railLabel: 'SIC',
      requiresInstitutionLookup: false,
      needsBeneficiaryAddress: false,
      recipientFields: const [
        RecipientFieldSpec(
          key: RecipientFieldKey.iban,
          label: 'Swiss IBAN',
          placeholder: 'CH93 0076 2011 6238 5295 7',
        ),
      ],
      buildDetails:
          ({
            required displayName,
            required accountType,
            required routing,
            required account,
            required iban,
            required swiftCode,
            required currency,
            required beneficiaryAddress,
          }) => {
            'schema': 'bank_ch',
            'accountType': accountType,
            ..._ownerName(displayName, accountType),
            'iban': iban.replaceAll(' ', '').toUpperCase(),
          },
    ),
  ];

  static BankRailDefinition bySchema(String schema) {
    final key = schema.trim().toLowerCase();
    for (final b in all) {
      if (b.schema == key || b.aliases.contains(key)) return b;
    }
    return all.first;
  }

  static Map<String, dynamic> _ownerName(
    String displayName,
    String accountType,
  ) {
    if (accountType == 'business') {
      return {'companyName': displayName};
    }
    final parts = displayName.trim().split(RegExp(r'\s+'));
    return {
      'firstName': parts.isNotEmpty ? parts.first : displayName,
      'lastName': parts.length > 1 ? parts.sublist(1).join(' ') : displayName,
    };
  }
}
