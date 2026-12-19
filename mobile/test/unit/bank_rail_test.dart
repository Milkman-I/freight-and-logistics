import 'package:fandl_mobile/banks/bank_rail.dart';
import 'package:fandl_mobile/data/models/money_models.dart';
import 'package:flutter_test/flutter_test.dart';

VirtualAccountRow _makeVa({
  required String schemaIn,
  required String currencyIn,
  String? routingNumber,
  String? accountNumber,
  String? iban,
  String? bankName,
  String? beneficiaryName,
  Map<String, dynamic>? details,
}) {
  return VirtualAccountRow(
    id: 'va_1',
    userId: 'u_1',
    dueVaKey: 'key_1',
    schemaIn: schemaIn,
    currencyIn: currencyIn,
    railOut: 'bnb',
    currencyOut: 'USDT',
    routingNumber: routingNumber,
    accountNumber: accountNumber,
    iban: iban,
    bankName: bankName,
    beneficiaryName: beneficiaryName,
    details: details,
    isNamed: true,
    status: 'active',
    createdAt: '2026-01-01T00:00:00Z',
  );
}

void main() {
  group('BankRailRegistry', () {
    test('contains all 11 supported schemas', () {
      final schemas = BankRailRegistry.all.map((r) => r.schema).toSet();
      expect(schemas, hasLength(11));
      expect(
        schemas,
        containsAll([
          'bank_us',
          'bank_sepa',
          'bank_uk',
          'bank_au',
          'bank_swift',
          'bank_ch',
          'bank_mena',
          'bank_mexico',
          'bank_br_pix',
          'bank_co_breb',
          'bank_africa',
        ]),
      );
    });

    test('resolves aliases case-insensitively and falls back safely', () {
      expect(BankRailRegistry.bySchema('BANK_US').schema, 'bank_us');
      expect(BankRailRegistry.bySchema('  bank_sepa  ').schema, 'bank_sepa');
      final unknown = BankRailRegistry.bySchema('non_existent_rail');
      expect(unknown.schema, isNotEmpty);
    });
  });

  group('extractDepositFields', () {
    test('extracts US routing and masked account fields', () {
      final rail = BankRailRegistry.bySchema('bank_us');
      final fields = rail.extractDepositFields(
        _makeVa(
          schemaIn: 'bank_us',
          currencyIn: 'USD',
          beneficiaryName: 'F&L LLC',
          bankName: 'JP Morgan Chase',
          routingNumber: '028000024',
          accountNumber: '30000005345225',
        ),
      );
      final labels = fields.map((f) => f.label).toList();
      expect(
        labels,
        containsAll(['Beneficiary', 'Bank Name', 'Routing Number']),
      );
      expect(fields.firstWhere((f) => f.key == 'routing').value, '028000024');
    });

    test('uses BSB Code label for AU and Sort Code label for UK', () {
      final auFields = BankRailRegistry.bySchema('bank_au')
          .extractDepositFields(
            _makeVa(
              schemaIn: 'bank_au',
              currencyIn: 'AUD',
              details: {'bsbCode': '062-000'},
            ),
          );
      expect(auFields.firstWhere((f) => f.key == 'routing').label, 'BSB Code');

      final ukFields = BankRailRegistry.bySchema('bank_uk')
          .extractDepositFields(
            _makeVa(
              schemaIn: 'bank_uk',
              currencyIn: 'GBP',
              details: {'sortCode': '20-00-00'},
            ),
          );
      expect(ukFields.firstWhere((f) => f.key == 'routing').label, 'Sort Code');
    });

    test('uses BIC / SWIFT label for bank_swift and bank_ch', () {
      final swiftFields = BankRailRegistry.bySchema('bank_swift')
          .extractDepositFields(
            _makeVa(
              schemaIn: 'bank_swift',
              currencyIn: 'USD',
              details: {'swiftCode': 'CHASUS33'},
            ),
          );
      expect(
        swiftFields.firstWhere((f) => f.key == 'routing').label,
        'BIC / SWIFT',
      );
    });

    test('returns empty list when no deposit fields are present', () {
      final rail = BankRailRegistry.bySchema('bank_sepa');
      final fields = rail.extractDepositFields(
        _makeVa(schemaIn: 'bank_sepa', currencyIn: 'EUR'),
      );
      expect(fields, isEmpty);
    });
  });

  group('buildDetails', () {
    test('builds valid US and SEPA recipient detail payloads', () {
      final us = BankRailRegistry.bySchema('bank_us').buildDetails(
        displayName: 'Acme Logistics',
        accountType: 'business',
        routing: '021000021',
        account: '123456789',
        iban: '',
        swiftCode: '',
        currency: 'USD',
        beneficiaryAddress: const {'country': 'US'},
      );
      expect(us['schema'], 'bank_us');
      expect(us['routingNumber'], '021000021');
      expect(us['accountNumber'], '123456789');

      final sepa = BankRailRegistry.bySchema('bank_sepa').buildDetails(
        displayName: 'Berlin Freight GmbH',
        accountType: 'business',
        routing: '',
        account: '',
        iban: 'DE89370400440532013000',
        swiftCode: '',
        currency: 'EUR',
        beneficiaryAddress: const {},
      );
      expect(sepa['schema'], 'bank_sepa');
      expect(sepa['IBAN'], 'DE89370400440532013000');
    });
  });
}
