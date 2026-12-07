import 'package:fandl_mobile/data/models/money_models.dart';
import 'package:fandl_mobile/data/repositories/auth_repository.dart';
import 'package:fandl_mobile/main.dart';
import 'package:fandl_mobile/ui/core/theme/fl_theme.dart';
import 'package:fandl_mobile/ui/core/widgets/fl_logo.dart';
import 'package:fandl_mobile/ui/core/widgets/fl_page_loader.dart';
import 'package:fandl_mobile/ui/features/auth/view_models/auth_view_model.dart';
import 'package:fandl_mobile/ui/features/auth/views/auth_view.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:google_fonts/google_fonts.dart';

void main() {
  setUpAll(() {
    GoogleFonts.config.allowRuntimeFetching = false;
  });

  group('Data models JSON serialization', () {
    test('OnboardingStatus round-trips through fromJson and toJson', () {
      final json = {
        'due_account_id': 'acc_123',
        'account_type': 'business',
        'country': 'US',
        'category': 'freight',
        'kyc_status': 'approved',
        'tos_status': 'accepted',
        'tos_url': 'https://example.com/tos',
        'open_tasks_count': 0,
      };
      final model = OnboardingStatus.fromJson(json);
      expect(model.hasAccount, isTrue);
      expect(model.kycStatus, 'approved');
      expect(model.toJson(), json);
    });

    test('VirtualAccountModel prefers IBAN over accountNumber for displayIdentifier', () {
      final va = VirtualAccountModel.fromJson({
        'id': 'va_1',
        'user_id': 'u_1',
        'schema_in': 'sepa',
        'currency_in': 'EUR',
        'rail_out': 'base',
        'currency_out': 'EURC',
        'iban': 'DE89370400440532013000',
        'account_number': '123456',
        'is_named': true,
        'status': 'active',
      });
      expect(va.displayIdentifier, 'DE89370400440532013000');
      expect(va.status, 'active');
    });

    test('TransferModel converts minor units and detects direction', () {
      final transfer = TransferModel.fromJson({
        'id': 'tx_1',
        'due_transfer_id': 'dt_1',
        'direction': 'in',
        'amount_minor': 12550,
        'currency': 'USD',
        'status': 'settled',
        'fee_minor': 0,
        'description': 'Freight Invoice',
        'counterparty': 'Acme Logistics',
        'category': 'collection',
        'created_at': '2026-12-07T00:00:00Z',
      });
      expect(transfer.isIncoming, isTrue);
      expect(transfer.amountMajor, closeTo(125.50, 0.001));
    });
  });

  group('Core UI widgets & Auth flow', () {
    testWidgets('FlLogo and FlPageLoader render without errors', (WidgetTester tester) async {
      await tester.pumpWidget(
        MaterialApp(
          theme: FlTheme.light(),
          home: const Scaffold(body: Center(child: FlLogo())),
        ),
      );
      expect(find.byType(FlLogo), findsOneWidget);

      await tester.pumpWidget(
        MaterialApp(
          theme: FlTheme.light(),
          home: const FlPageLoader(message: 'Loading F&L'),
        ),
      );
      expect(find.text('Loading F&L'), findsOneWidget);
    });

    testWidgets('FandlApp redirects unauthenticated user to WelcomeView then AuthView', (
      WidgetTester tester,
    ) async {
      await tester.pumpWidget(const FandlApp(showBootLoader: false));
      await tester.pumpAndSettle();

      expect(find.text('OPEN YOUR ACCOUNT'), findsOneWidget);
      expect(find.text('SIGN IN'), findsOneWidget);

      await tester.tap(find.text('SIGN IN'));
      await tester.pumpAndSettle();

      expect(find.text('Welcome back'), findsOneWidget);
    });

    testWidgets('AuthView validates invalid email and missing ToS consent', (
      WidgetTester tester,
    ) async {
      final vm = AuthViewModel(authRepository: AuthRepository());
      await tester.pumpWidget(
        MaterialApp(
          theme: FlTheme.light(),
          home: AuthView(viewModel: vm, isSignup: true),
        ),
      );

      final submitBtn = find.widgetWithText(FilledButton, 'OPEN ACCOUNT');
      await tester.ensureVisible(submitBtn);
      await tester.enterText(find.byType(TextField).at(2), 'bad-email');
      await tester.tap(submitBtn);
      await tester.pump();

      expect(find.text('That email does not look right — check and try again.'), findsOneWidget);

      await tester.enterText(find.byType(TextField).at(2), 'ops@freight.xyz');
      await tester.ensureVisible(submitBtn);
      await tester.tap(submitBtn);
      await tester.pump();

      expect(
        find.text('Please agree to the Terms of Service & Privacy Policy to continue.'),
        findsOneWidget,
      );
    });
  });
}
