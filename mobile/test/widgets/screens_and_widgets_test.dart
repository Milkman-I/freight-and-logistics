import 'package:fandl_mobile/core/theme/app_theme.dart';
import 'package:fandl_mobile/core/widgets/fl_widgets.dart';
import 'package:fandl_mobile/data/models/money_models.dart';
import 'package:fandl_mobile/data/models/onboarding_models.dart';
import 'package:fandl_mobile/data/services/api_client.dart';
import 'package:fandl_mobile/data/services/backend_api.dart';
import 'package:fandl_mobile/ui/features/accounts/accounts_widgets.dart';
import 'package:fandl_mobile/ui/features/accounts/link_wallet_sheet.dart';
import 'package:fandl_mobile/ui/features/accounts/open_va_sheet.dart';
import 'package:fandl_mobile/ui/features/profile/profile_screen.dart';
import 'package:fandl_mobile/ui/features/transfers/send_transfer_screen.dart';
import 'package:fandl_mobile/ui/state/app_state.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

class _WidgetFakeApi extends BackendApi {
  bool throwEndorsementRequired = false;
  bool linkWalletCalled = false;
  String? linkedAddress;
  String? linkedNetwork;
  bool linkedPrimary = false;
  List<AvailableBankChannel> channels = const [];
  List<WalletRow> wallets = const [];
  List<RecipientRow> recipients = const [];
  OnboardingStatus onboardingStatus = const OnboardingStatus(
    dueAccountId: 'acct_1',
    accountType: 'individual',
    country: 'DE',
    kycStatus: 'pending',
    tosStatus: 'pending',
  );
  ComplianceTasksResponse compliance = const ComplianceTasksResponse(
    tasks: [],
    endorsements: [],
  );

  @override
  Future<OnboardingStatus> getOnboardingStatus({bool sync = false}) async =>
      onboardingStatus;

  @override
  Future<RuntimeConfig> getRuntimeConfig() async => const RuntimeConfig(
    defaultSettlementRail: 'bnb',
    isSandbox: false,
    enableSandboxTools: false,
  );

  @override
  Future<List<WalletRow>> listWallets({bool sync = false}) async => wallets;

  @override
  Future<dynamic> getWalletBalance(String walletId) async => {'balances': []};

  @override
  Future<List<VirtualAccountRow>> listVirtualAccounts({
    bool sync = false,
  }) async => const [];

  @override
  Future<List<RecipientRow>> listRecipients({bool sync = false}) async =>
      recipients;

  @override
  Future<List<TransferRow>> listTransfers({bool sync = false}) async =>
      const [];

  @override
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
  }) async =>
      (bankChannels: channels, withdrawalChannels: const <WithdrawalChannel>[]);

  @override
  Future<ComplianceTasksResponse> getComplianceTasks({
    bool sync = false,
  }) async => compliance;

  @override
  Future<VirtualAccountRow> createVirtualAccount({
    required String walletId,
    required String schemaIn,
    required String currencyIn,
    String? currencyOut,
    String? railOut,
  }) async {
    if (throwEndorsementRequired) {
      throw ApiException(
        statusCode: 400,
        code: 'endorsement_required',
        message: 'Required endorsements not approved yet: eur_va_named_v1',
        fields: {
          'missing_endorsements': ['eur_va_named_v1'],
        },
      );
    }
    return VirtualAccountRow(
      id: 'va_new',
      userId: 'u1',
      dueVaKey: 'k1',
      schemaIn: schemaIn,
      currencyIn: currencyIn,
      railOut: railOut ?? 'bnb',
      currencyOut: currencyOut ?? 'USDT',
      isNamed: true,
      status: 'active',
      createdAt: '2026-01-01T00:00:00Z',
    );
  }

  @override
  Future<WalletRow> linkExternalWallet({
    required String address,
    String networkFamily = 'evm',
    bool setPrimary = false,
  }) async {
    linkWalletCalled = true;
    linkedAddress = address;
    linkedNetwork = networkFamily;
    linkedPrimary = setPrimary;
    return WalletRow(
      id: 'w_ext',
      userId: 'u1',
      kind: 'external',
      address: address,
      networkFamily: networkFamily,
      isPrimary: setPrimary,
      createdAt: '2026-01-01T00:00:00Z',
    );
  }

  @override
  Future<TransferQuote> quoteTransfer({
    required String sourceRail,
    required String sourceCurrency,
    required String sourceAmount,
    required String destRail,
    required String destCurrency,
  }) async {
    return const TransferQuote(
      token: 'qt_widget_12345',
      destinationAmount: '91.00',
      destinationCurrency: 'EUR',
      fee: '1.00',
      fxRate: '0.92',
    );
  }
}

class _TestAppState extends AppState {
  _TestAppState(_WidgetFakeApi api) : super(api: api);

  @override
  bool get isSignedIn => true;

  @override
  String get userEmail => 'tester@fandl.app';

  @override
  String get userName => 'Test User';
}

Widget _wrapWithState(_TestAppState state, Widget child) {
  return ChangeNotifierProvider<AppState>.value(
    value: state,
    child: MaterialApp(
      theme: AppTheme.light(),
      home: Scaffold(body: child),
    ),
  );
}

void main() {
  group('Core widgets', () {
    testWidgets('FlErrorBanner renders message and invokes action callback', (
      tester,
    ) async {
      var retried = false;
      await tester.pumpWidget(
        MaterialApp(
          theme: AppTheme.light(),
          home: Scaffold(
            body: FlErrorBanner(
              message: 'Network failed',
              actionLabel: 'Retry',
              onAction: () => retried = true,
            ),
          ),
        ),
      );
      expect(find.text('Network failed'), findsOneWidget);
      await tester.tap(find.text('Retry'));
      expect(retried, isTrue);
    });

    testWidgets('AccountsPillSwitcher calls onChanged for each tab', (
      tester,
    ) async {
      AccountsTab? picked;
      await tester.pumpWidget(
        MaterialApp(
          theme: AppTheme.light(),
          home: Scaffold(
            body: AccountsPillSwitcher(
              selected: AccountsTab.virtualAccounts,
              onChanged: (tab) => picked = tab,
            ),
          ),
        ),
      );
      await tester.tap(find.text('Wallets'));
      expect(picked, AccountsTab.wallets);
    });
  });

  group('OpenVirtualAccountSheet', () {
    testWidgets('shows empty state when no channels are unlocked', (
      tester,
    ) async {
      final api = _WidgetFakeApi();
      final state = _TestAppState(api);
      await state.bootstrap();

      await tester.pumpWidget(
        _wrapWithState(state, const OpenVirtualAccountSheet()),
      );
      expect(
        find.textContaining('No virtual account rails are currently unlocked'),
        findsOneWidget,
      );
    });

    testWidgets(
      'shows optional eur_va_named_v1 banner for individual EUR SEPA',
      (tester) async {
        final api = _WidgetFakeApi()
          ..channels = const [
            AvailableBankChannel(
              schemaIn: 'bank_sepa',
              currencyIn: 'EUR',
              currencyOut: 'USDT',
              rail: 'sepa',
              endorsementsRequired: [],
            ),
          ];
        final state = _TestAppState(api);
        await state.bootstrap();

        await tester.pumpWidget(
          _wrapWithState(state, const OpenVirtualAccountSheet()),
        );
        expect(find.textContaining('eur_va_named_v1'), findsOneWidget);
        expect(find.text('Request'), findsOneWidget);
      },
    );

    testWidgets('shows Request Endorsement CTA on 400 endorsement_required', (
      tester,
    ) async {
      final api = _WidgetFakeApi()
        ..throwEndorsementRequired = true
        ..wallets = const [
          WalletRow(
            id: 'w1',
            userId: 'u1',
            kind: 'due_vault',
            address: '0x123',
            networkFamily: 'evm',
            isPrimary: true,
            createdAt: '2026-01-01T00:00:00Z',
          ),
        ]
        ..channels = const [
          AvailableBankChannel(
            schemaIn: 'bank_sepa',
            currencyIn: 'EUR',
            currencyOut: 'USDT',
            rail: 'sepa',
            endorsementsRequired: ['eur_va_named_v1'],
          ),
        ];
      final state = _TestAppState(api);
      await state.bootstrap();

      await tester.pumpWidget(
        _wrapWithState(state, const OpenVirtualAccountSheet()),
      );
      await tester.tap(find.text('Create Virtual Account'));
      await tester.pumpAndSettle();

      expect(find.text('Request Endorsement'), findsOneWidget);
    });
  });

  group('LinkExternalWalletSheet', () {
    testWidgets('validates empty address and links valid wallet', (
      tester,
    ) async {
      final api = _WidgetFakeApi();
      final state = _TestAppState(api);
      await state.bootstrap();

      await tester.pumpWidget(
        _wrapWithState(state, const LinkExternalWalletSheet()),
      );
      await tester.tap(find.text('Link Wallet'));
      await tester.pump();
      expect(find.text('Enter a wallet address.'), findsOneWidget);

      await tester.enterText(
        find.byType(TextField),
        '0x1234567890abcdef1234567890abcdef12345678',
      );
      await tester.tap(find.byType(SwitchListTile));
      await tester.tap(find.text('Link Wallet'));
      await tester.pumpAndSettle();

      expect(api.linkWalletCalled, isTrue);
      expect(api.linkedPrimary, isTrue);
      expect(api.linkedNetwork, 'evm');
    });
  });

  group('SendTransferScreen', () {
    testWidgets('fetches quote and shows summary with typed TransferQuote', (
      tester,
    ) async {
      final api = _WidgetFakeApi()
        ..wallets = const [
          WalletRow(
            id: 'w1',
            userId: 'u1',
            kind: 'due_vault',
            address: '0x123',
            networkFamily: 'evm',
            isPrimary: true,
            createdAt: '2026-01-01T00:00:00Z',
          ),
        ]
        ..recipients = const [
          RecipientRow(
            id: 'r1',
            userId: 'u1',
            dueRecipientId: 'dr_1',
            label: 'Berlin Supplier',
            schema: 'bank_sepa',
            isExternal: true,
            isActive: true,
            details: {'currency': 'EUR'},
            createdAt: '2026-01-01T00:00:00Z',
          ),
        ];
      final state = _TestAppState(api);
      await state.bootstrap();

      await tester.pumpWidget(
        _wrapWithState(state, const SendTransferScreen()),
      );
      await tester.enterText(find.byType(TextField).first, '100');
      await tester.tap(find.text('Get Live Quote'));
      await tester.pumpAndSettle();

      expect(find.text('Quote Summary'), findsOneWidget);
      expect(find.text('91.00 EUR'), findsOneWidget);
      expect(find.text('1.00'), findsOneWidget);
      expect(find.text('0.92'), findsOneWidget);
      await tester.scrollUntilVisible(
        find.text('Review & Send'),
        100,
        scrollable: find.byType(Scrollable).first,
      );
      expect(find.text('Review & Send'), findsOneWidget);
    });
  });

  group('ProfileScreen', () {
    testWidgets('shows Account Setup buttons when ToS/KYC incomplete', (
      tester,
    ) async {
      final api = _WidgetFakeApi();
      final state = _TestAppState(api);
      await state.bootstrap();

      await tester.pumpWidget(_wrapWithState(state, const ProfileScreen()));
      expect(find.text('Account Setup'), findsOneWidget);
      expect(find.text('Accept ToS'), findsOneWidget);
      expect(find.text('Complete KYC'), findsOneWidget);
      expect(find.text('eur_va_named_v1'), findsOneWidget);
    });

    testWidgets('hides Account Setup card when ToS accepted & KYC approved', (
      tester,
    ) async {
      final api = _WidgetFakeApi()
        ..onboardingStatus = const OnboardingStatus(
          dueAccountId: 'acct_1',
          kycStatus: 'approved',
          tosStatus: 'accepted',
        );
      final state = _TestAppState(api);
      await state.bootstrap();

      await tester.pumpWidget(_wrapWithState(state, const ProfileScreen()));
      expect(find.text('Accept ToS'), findsNothing);
      expect(find.text('Complete KYC'), findsNothing);
    });
  });
}
