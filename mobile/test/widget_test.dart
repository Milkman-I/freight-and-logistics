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

  test('parseWalletBalances handles Due list/map shapes cleanly', () {
    expect(
      parseWalletBalances({
        'balances': [
          {'token': 'USDC', 'balance': '125.50'},
          {'token': 'USDT', 'balance': '74.50'},
        ],
      }),
      {'USDC': 125.50, 'USDT': 74.50},
    );
    expect(
      parseWalletBalances([
        {'currency': 'USDC', 'amount': '42.25'},
      ]),
      {'USDC': 42.25},
    );
    expect(
      parseWalletBalances({
        'balances': [
          {'currency': 'USDC', 'amount': '80'},
          {'currency': 'USDC', 'amount': '20'},
        ],
      }),
      {'USDC': 100.0},
    );
    expect(parseWalletBalances({'balances': []}), isEmpty);
    expect(parseWalletBalances(null), isEmpty);
  });

  test('RuntimeConfig matches /api/meta/config schema', () {
    final live = RuntimeConfig.fromJson({'is_sandbox': false});
    expect(live.defaultSettlementRail, 'bnb');
    expect(live.isSandbox, isFalse);
    expect(live.enableSandboxTools, isFalse);

    final sandbox = RuntimeConfig.fromJson({'is_sandbox': true});
    expect(sandbox.defaultSettlementRail, 'base-sepolia');
    expect(sandbox.isSandbox, isTrue);

    final explicit = RuntimeConfig.fromJson({
      'default_settlement_rail': 'base',
      'is_sandbox': false,
      'enable_sandbox_tools': true,
    });
    expect(explicit.defaultSettlementRail, 'base');
    expect(explicit.enableSandboxTools, isTrue);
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

  test('TransferQuote parses nested Due fee, rate, and executable token', () {
    final quote = TransferQuote.fromJson({
      'token': 'qt_abc123456789',
      'fxRate': '0.92',
      'source': {'totalFee': '1.25'},
      'destination': {'amount': '91.00', 'currency': 'EUR'},
    });
    expect(quote.hasExecutableToken, isTrue);
    expect(quote.token, 'qt_abc123456789');
    expect(quote.destinationAmount, '91.00');
    expect(quote.destinationCurrency, 'EUR');
    expect(quote.fee, '1.25');
    expect(quote.fxRate, '0.92');

    final empty = TransferQuote.fromJson(const {});
    expect(empty.hasExecutableToken, isFalse);
    expect(empty.fee, '0.00');
    expect(empty.fxRate, '1.00');
  });
}
