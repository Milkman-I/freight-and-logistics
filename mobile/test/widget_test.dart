import 'package:fandl_mobile/banks/bank_rail.dart';
import 'package:fandl_mobile/core/widgets/fl_icons.dart';
import 'package:fandl_mobile/data/models/money_models.dart';
import 'package:fandl_mobile/data/services/backend_api.dart';
import 'package:fandl_mobile/main.dart';
import 'package:fandl_mobile/ui/state/app_state.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('FandLApp renders welcome screen and navigates to sign in', (
    tester,
  ) async {
    final appState = AppState();
    await tester.pumpWidget(FandLApp(appState: appState));
    await tester.pumpAndSettle();

    expect(find.text('Get Started'), findsOneWidget);
    expect(find.text('Sign In'), findsOneWidget);

    await tester.ensureVisible(find.text('Sign In'));
    await tester.tap(find.text('Sign In'));
    await tester.pumpAndSettle();

    expect(find.text('Welcome back'), findsOneWidget);
    expect(find.text('Forgot password?'), findsOneWidget);
  });

  test('BankRailRegistry exposes all 11 rails with Due-aligned schemas', () {
    expect(BankRailRegistry.all.length, 11);

    final au = BankRailRegistry.bySchema('bank_au').buildDetails(
      displayName: 'Acme Pty',
      accountType: 'business',
      routing: '062000',
      account: '12345678',
      iban: '',
      swiftCode: '',
      currency: 'AUD',
      beneficiaryAddress: {'line1': '1 George St', 'country': 'AU'},
    );
    expect(au['bsbCode'], '062000');
    expect(au.containsKey('beneficiaryAddress'), isTrue);

    final africa = BankRailRegistry.bySchema('bank_africa').buildDetails(
      displayName: 'Ada Obi',
      accountType: 'individual',
      routing: '058',
      account: '0123456789',
      iban: '',
      swiftCode: '',
      currency: 'NGN',
      beneficiaryAddress: const {},
    );
    expect(africa['financialInstitutionId'], '058');
    expect(africa['accountName'], 'Ada Obi');
    expect(africa.containsKey('accountType'), isFalse);

    final pix = BankRailRegistry.bySchema('bank_br_pix').buildDetails(
      displayName: 'Joao',
      accountType: 'individual',
      routing: '',
      account: 'joao@example.com',
      iban: '',
      swiftCode: '',
      currency: 'BRL',
      beneficiaryAddress: const {},
    );
    expect(pix, {'schema': 'bank_br_pix', 'pixKey': 'joao@example.com'});

    final breb = BankRailRegistry.bySchema('bank_co_breb').buildDetails(
      displayName: 'Carlos',
      accountType: 'individual',
      routing: '',
      account: 'carlos-breb',
      iban: '',
      swiftCode: '',
      currency: 'COP',
      beneficiaryAddress: const {},
    );
    expect(breb, {
      'schema': 'bank_co_breb',
      'name': 'Carlos',
      'key': 'carlos-breb',
    });
  });

  test(
    'parseWalletBalanceUsd handles Due list/map responses and fallbacks',
    () {
      expect(
        parseWalletBalanceUsd({
          'balances': [
            {'token': 'USDC', 'balance': '125.50'},
            {'token': 'USDT', 'balance': '74.50'},
          ],
        }),
        closeTo(200.0, 0.001),
      );
      expect(
        parseWalletBalanceUsd([
          {'currency': 'USDC', 'amount': '42.25'},
        ]),
        closeTo(42.25, 0.001),
      );
      expect(
        parseWalletBalanceUsd({
          'items': [
            {'usd_value': '10.0'},
          ],
        }),
        closeTo(10.0, 0.001),
      );
      expect(
        parseWalletBalanceUsd({'total_usd': '99.9'}),
        closeTo(99.9, 0.001),
      );
      expect(
        parseWalletBalanceUsd({
          'data': [
            {'token': 'USDT', 'available': '300.75'},
          ],
        }),
        closeTo(300.75, 0.001),
      );
      expect(
        parseWalletBalanceUsd({'USDC': '150.25', 'USDT': 49.75}),
        closeTo(200.0, 0.001),
      );
      expect(
        parseWalletBalanceUsd({
          'balances': {
            'USDC': {'amount': '80'},
            'USDT': '20',
          },
        }),
        closeTo(100.0, 0.001),
      );
      expect(parseWalletBalanceUsd(null), 0);
    },
  );

  test('RuntimeConfig aligns default rails and currencies with backend', () {
    final live = RuntimeConfig.fromJson({'is_sandbox': false});
    expect(live.defaultSettlementRail, 'bnb');
    expect(live.effectiveSettlementCurrency, 'USDT');

    final sandbox = RuntimeConfig.fromJson({'is_sandbox': true});
    expect(sandbox.defaultSettlementRail, 'base-sepolia');
    expect(sandbox.effectiveSettlementCurrency, 'USDC');

    final explicit = RuntimeConfig.fromJson({
      'default_settlement_rail': 'base',
      'default_settlement_currency': 'EURC',
      'is_sandbox': false,
    });
    expect(explicit.defaultSettlementRail, 'base');
    expect(explicit.effectiveSettlementCurrency, 'EURC');
  });

  test(
    'BackendApi.extractStringList handles lists, maps, and nulls safely',
    () {
      expect(BackendApi.extractStringList(['ach', 'wire', '']), [
        'ach',
        'wire',
      ]);
      expect(
        BackendApi.extractStringList({'bank_us': true, 'bank_sepa': false}),
        ['bank_us', 'bank_sepa'],
      );
      expect(BackendApi.extractStringList(null), isEmpty);
      expect(BackendApi.extractStringList(123), isEmpty);
    },
  );

  test('SVG icon helpers map countries, currencies, and rails cleanly', () {
    expect(CountryFlagSvg.assetForCountry('US'), 'assets/svg/flags/us.svg');
    expect(CountryFlagSvg.assetForCountry('DE'), 'assets/svg/flags/eu.svg');
    expect(CountryFlagSvg.assetForCountry('ZZ'), 'assets/svg/flags/global.svg');

    expect(CurrencyFlagSvg.assetForCurrency('USD'), 'assets/svg/flags/us.svg');
    expect(
      CurrencyFlagSvg.assetForCurrency('USDT'),
      'assets/svg/rails/crypto.svg',
    );
    expect(CurrencyFlagSvg.assetForCurrency('EUR'), 'assets/svg/flags/eu.svg');

    expect(RailIconSvg.assetForRail('ach'), 'assets/svg/rails/ach.svg');
    expect(RailIconSvg.assetForRail('bank_us'), 'assets/svg/rails/ach.svg');
    expect(RailIconSvg.assetForRail('swift'), 'assets/svg/rails/swift.svg');
    expect(RailIconSvg.assetForRail('sepa'), 'assets/svg/rails/sepa.svg');
    expect(
      RailIconSvg.assetForRail('base-sepolia'),
      'assets/svg/rails/crypto.svg',
    );
  });
}
