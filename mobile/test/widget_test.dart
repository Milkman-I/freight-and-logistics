import 'package:fandl_mobile/banks/bank_rail.dart';
import 'package:fandl_mobile/main.dart';
import 'package:fandl_mobile/ui/state/app_state.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('FandLApp renders welcome screen and navigates to sign in', (tester) async {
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
}
