import 'package:fandl_mobile/data/models/money_models.dart';
import 'package:fandl_mobile/data/models/onboarding_models.dart';
import 'package:fandl_mobile/data/services/backend_api.dart';
import 'package:fandl_mobile/ui/state/app_state.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

class _FakeBackendApi extends BackendApi {
  OnboardingStatus onboardingStatus = const OnboardingStatus(
    dueAccountId: 'acct_1',
    accountType: 'business',
    country: 'US',
    kycStatus: 'approved',
    tosStatus: 'accepted',
  );
  RuntimeConfig runtimeConfig = const RuntimeConfig(
    defaultSettlementRail: 'bnb',
    isSandbox: false,
    enableSandboxTools: false,
  );
  List<WalletRow> wallets = const [];
  Map<String, dynamic> walletBalances = {};
  List<VirtualAccountRow> virtualAccounts = const [];
  List<RecipientRow> recipients = const [];
  List<TransferRow> transfers = const [];
  ComplianceTasksResponse compliance = const ComplianceTasksResponse(
    tasks: [],
    endorsements: [],
  );
  EndorsementRequestResponse endorsementResponse =
      const EndorsementRequestResponse(
        code: 'usd_pr_bank_v1',
        status: 'pending',
        openSubmissionId: 'sub_1',
      );
  String? submissionLink = 'https://example.com/verify';
  bool throwOnRuntimeConfig = false;
  bool throwOnOnboarding = false;
  bool throwOnTransfers = false;
  int getSubmissionLinkCalls = 0;
  int getComplianceCalls = 0;

  @override
  Future<OnboardingStatus> getOnboardingStatus({bool sync = false}) async {
    if (throwOnOnboarding) throw Exception('Onboarding failed');
    return onboardingStatus;
  }

  @override
  Future<RuntimeConfig> getRuntimeConfig() async {
    if (throwOnRuntimeConfig) throw Exception('Config unavailable');
    return runtimeConfig;
  }

  @override
  Future<List<WalletRow>> listWallets({bool sync = false}) async => wallets;

  @override
  Future<dynamic> getWalletBalance(String walletId) async =>
      walletBalances[walletId] ?? {'balances': []};

  @override
  Future<List<VirtualAccountRow>> listVirtualAccounts({
    bool sync = false,
  }) async => virtualAccounts;

  @override
  Future<List<RecipientRow>> listRecipients({bool sync = false}) async =>
      recipients;

  @override
  Future<List<TransferRow>> listTransfers({bool sync = false}) async {
    if (throwOnTransfers) throw Exception('Transfers down');
    return transfers;
  }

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
  }) async => (
    bankChannels: const <AvailableBankChannel>[],
    withdrawalChannels: const <WithdrawalChannel>[],
  );

  @override
  Future<ComplianceTasksResponse> getComplianceTasks({
    bool sync = false,
  }) async {
    getComplianceCalls++;
    return compliance;
  }

  @override
  Future<EndorsementRequestResponse> requestEndorsement(String code) async =>
      endorsementResponse;

  @override
  Future<String?> getSubmissionLink(String submissionId) async {
    getSubmissionLinkCalls++;
    return submissionLink;
  }
}

class _SignedInAppState extends AppState {
  _SignedInAppState({required BackendApi api}) : super(api: api);

  @override
  bool get isSignedIn => true;
}

WalletRow _wallet(String id, {bool isPrimary = false, String family = 'evm'}) {
  return WalletRow(
    id: id,
    userId: 'u1',
    kind: 'due_vault',
    address: '0x$id',
    networkFamily: family,
    isPrimary: isPrimary,
    createdAt: '2026-01-01T00:00:00Z',
  );
}

void main() {
  group('AppState basics', () {
    test('defaults and toggle helpers work predictably', () {
      final state = AppState(api: _FakeBackendApi());
      expect(state.themeMode, ThemeMode.light);
      expect(state.hideBalances, isFalse);
      expect(state.needsOnboarding, isTrue);
      expect(state.primaryWallet, isNull);
      expect(state.totalUsdBalance, 0);
      expect(state.settlementRail, 'bnb');
      expect(state.settlementCurrency, 'USDT');

      state.toggleThemeMode();
      expect(state.themeMode, ThemeMode.dark);
      state.toggleHideBalances();
      expect(state.hideBalances, isTrue);
    });
  });

  group('AppState.bootstrap & refreshDashboard', () {
    test('falls back to live RuntimeConfig when config call fails', () async {
      final api = _FakeBackendApi()..throwOnRuntimeConfig = true;
      final state = _SignedInAppState(api: api);

      await state.bootstrap();
      expect(state.loading, isFalse);
      expect(state.error, isNull);
      expect(state.settlementRail, 'bnb');
      expect(state.settlementCurrency, 'USDT');
      expect(api.getComplianceCalls, 1);
    });

    test('skips dashboard and compliance when dueAccountId is null', () async {
      final api = _FakeBackendApi()
        ..onboardingStatus = const OnboardingStatus(
          kycStatus: 'not_started',
          tosStatus: 'pending',
        );
      final state = _SignedInAppState(api: api);

      await state.bootstrap();
      expect(state.needsOnboarding, isTrue);
      expect(api.getComplianceCalls, 0);
    });

    test('captures top-level onboarding error without throwing', () async {
      final api = _FakeBackendApi()..throwOnOnboarding = true;
      final state = _SignedInAppState(api: api);

      await state.bootstrap();
      expect(state.loading, isFalse);
      expect(state.error, contains('Onboarding failed'));
      state.clearError();
      expect(state.error, isNull);
    });

    test(
      'isolates partial failures and prunes deleted wallet balances',
      () async {
        final api = _FakeBackendApi()
          ..wallets = [_wallet('w1', isPrimary: true), _wallet('w2')]
          ..walletBalances = {
            'w1': {
              'balances': [
                {'currency': 'USDT', 'amount': '100.0'},
                {'currency': 'EUR', 'amount': '50.0'},
              ],
            },
            'w2': {
              'balances': [
                {'currency': 'USDC', 'amount': '25.5'},
              ],
            },
          }
          ..throwOnTransfers = true;

        final state = _SignedInAppState(api: api);
        await state.refreshDashboard();

        // Partial failure recorded, wallets still loaded
        expect(state.error, contains('Transfers'));
        expect(state.wallets, hasLength(2));
        expect(state.primaryWallet?.id, 'w1');
        // Only USD-pegged tokens summed into totalUsdBalance
        expect(state.totalUsdBalance, 125.5);
        // Sorted descending, includes EUR pill
        expect(state.balanceEntries.map((e) => e.key), ['USDT', 'EUR', 'USDC']);

        // Remove w2 and verify stale balance is pruned
        api.wallets = [_wallet('w1', isPrimary: true)];
        api.throwOnTransfers = false;
        await state.refreshDashboard();
        expect(state.error, isNull);
        expect(state.walletUsdBalances.containsKey('w2'), isFalse);
        expect(state.totalUsdBalance, 100.0);
      },
    );

    test('uses USDC in sandbox mode', () async {
      final api = _FakeBackendApi()
        ..runtimeConfig = const RuntimeConfig(
          defaultSettlementRail: 'base-sepolia',
          isSandbox: true,
          enableSandboxTools: true,
        );
      final state = _SignedInAppState(api: api);
      await state.bootstrap();
      expect(state.settlementRail, 'base-sepolia');
      expect(state.settlementCurrency, 'USDC');
    });
  });

  group('AppState.requestEndorsementWithLink', () {
    test('fetches submission link when openSubmissionId present', () async {
      final api = _FakeBackendApi();
      final state = _SignedInAppState(api: api);

      final result = await state.requestEndorsementWithLink('usd_pr_bank_v1');
      expect(api.getSubmissionLinkCalls, 1);
      expect(api.getComplianceCalls, 1);
      expect(result.verificationUrl, 'https://example.com/verify');
    });

    test('skips submission link call when openSubmissionId is null', () async {
      final api = _FakeBackendApi()
        ..endorsementResponse = const EndorsementRequestResponse(
          code: 'eur_va_named_v1',
          status: 'approved',
        );
      final state = _SignedInAppState(api: api);

      final result = await state.requestEndorsementWithLink('eur_va_named_v1');
      expect(api.getSubmissionLinkCalls, 0);
      expect(api.getComplianceCalls, 1);
      expect(result.verificationUrl, isNull);
    });
  });

  group('AppState.signOut', () {
    test('clears all cached dashboard and onboarding data', () async {
      final api = _FakeBackendApi()
        ..wallets = [_wallet('w1', isPrimary: true)]
        ..walletBalances = {
          'w1': {
            'balances': [
              {'currency': 'USDT', 'amount': '50'},
            ],
          },
        };
      final state = _SignedInAppState(api: api);
      await state.bootstrap();
      expect(state.wallets, hasLength(1));
      expect(state.totalUsdBalance, 50.0);

      await state.signOut();
      expect(state.onboarding, isNull);
      expect(state.compliance, isNull);
      expect(state.wallets, isEmpty);
      expect(state.walletUsdBalances, isEmpty);
      expect(state.currencyBalances, isEmpty);
      expect(state.virtualAccounts, isEmpty);
      expect(state.recipients, isEmpty);
      expect(state.transfers, isEmpty);
      expect(state.availableChannels, isEmpty);
      expect(state.withdrawalChannels, isEmpty);
    });
  });
}
