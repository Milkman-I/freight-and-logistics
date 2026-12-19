import 'package:fandl_mobile/data/models/money_models.dart';
import 'package:fandl_mobile/data/models/onboarding_models.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('parseWalletBalances', () {
    test('parses standard Due balances object and aggregates duplicates', () {
      final result = parseWalletBalances({
        'balances': [
          {'currency': 'USDC', 'amount': '100.50'},
          {'currency': 'usdc', 'amount': 24.5},
          {'token': 'USDT', 'balance': '50.25'},
          {'token': 'EUR', 'balance': '12.00'},
        ],
      });
      expect(result, {'USDC': 125.0, 'USDT': 50.25, 'EUR': 12.0});
    });

    test('parses top-level list shape', () {
      final result = parseWalletBalances([
        {'currency': 'DAI', 'amount': '42.1'},
        {'token': 'PYUSD', 'balance': 7.9},
      ]);
      expect(result, {'DAI': 42.1, 'PYUSD': 7.9});
    });

    test('ignores zero, blank key, NaN, Infinity, and malformed entries', () {
      final result = parseWalletBalances({
        'balances': [
          {'currency': 'USDC', 'amount': '0'},
          {'currency': 'USDT', 'amount': 0},
          {'currency': '   ', 'amount': '99'},
          {'currency': 'DAI', 'amount': 'not-a-number'},
          {'currency': 'USDS', 'amount': 'NaN'},
          {'currency': 'EURC', 'amount': 'Infinity'},
          {'currency': 'BRLA', 'amount': null},
          'not-a-map',
          123,
          null,
          {'currency': 'USDC', 'amount': '15.75'},
        ],
      });
      expect(result, {'USDC': 15.75});
    });

    test('returns empty map for null, empty, or unexpected shapes', () {
      expect(parseWalletBalances(null), isEmpty);
      expect(parseWalletBalances('bad'), isEmpty);
      expect(parseWalletBalances(42), isEmpty);
      expect(parseWalletBalances({}), isEmpty);
      expect(parseWalletBalances({'balances': 'not-a-list'}), isEmpty);
      expect(parseWalletBalances({'balances': []}), isEmpty);
    });
  });

  group('RuntimeConfig.fromJson', () {
    test('defaults live and sandbox rails accurately', () {
      final live = RuntimeConfig.fromJson({'is_sandbox': false});
      expect(live.defaultSettlementRail, 'bnb');
      expect(live.isSandbox, isFalse);
      expect(live.enableSandboxTools, isFalse);

      final sandbox = RuntimeConfig.fromJson({'is_sandbox': true});
      expect(sandbox.defaultSettlementRail, 'base-sepolia');
      expect(sandbox.isSandbox, isTrue);
      expect(sandbox.enableSandboxTools, isFalse);
    });

    test('falls back when rail is blank or whitespace', () {
      final blank = RuntimeConfig.fromJson({
        'default_settlement_rail': '   ',
        'is_sandbox': true,
        'enable_sandbox_tools': true,
      });
      expect(blank.defaultSettlementRail, 'base-sepolia');
      expect(blank.enableSandboxTools, isTrue);
    });

    test('respects explicit rail and sandbox tools flag', () {
      final explicit = RuntimeConfig.fromJson({
        'default_settlement_rail': 'base',
        'is_sandbox': false,
        'enable_sandbox_tools': true,
      });
      expect(explicit.defaultSettlementRail, 'base');
      expect(explicit.isSandbox, isFalse);
      expect(explicit.enableSandboxTools, isTrue);
    });
  });

  group('TransferQuote.fromJson', () {
    test('parses primary Due nested response shape', () {
      final quote = TransferQuote.fromJson({
        'token': 'qt_live_token_12345',
        'fxRate': '0.9234',
        'source': {'totalFee': '1.25', 'currency': 'USDC'},
        'destination': {'amount': '91.00', 'currency': 'EUR'},
      });
      expect(quote.hasExecutableToken, isTrue);
      expect(quote.token, 'qt_live_token_12345');
      expect(quote.destinationAmount, '91.00');
      expect(quote.destinationCurrency, 'EUR');
      expect(quote.fee, '1.25');
      expect(quote.fxRate, '0.9234');
    });

    test('supports fallback key variants', () {
      final quote = TransferQuote.fromJson({
        'quote_token': 'qt_fallback_12345',
        'amount_out': '450.00',
        'total_fee': '2.00',
        'fx_rate': '3.6725',
      });
      expect(quote.hasExecutableToken, isTrue);
      expect(quote.token, 'qt_fallback_12345');
      expect(quote.destinationAmount, '450.00');
      expect(quote.destinationCurrency, '');
      expect(quote.fee, '2.00');
      expect(quote.fxRate, '3.6725');
    });

    test(
      'reads destination fee when source fee absent and handles non-maps',
      () {
        final quote = TransferQuote.fromJson({
          'source': 'unexpected',
          'destination': {'fee': '0.75', 'amount': '100', 'currency': 'GBP'},
          'rate': 0.79,
        });
        expect(quote.hasExecutableToken, isFalse);
        expect(quote.fee, '0.75');
        expect(quote.fxRate, '0.79');
        expect(quote.destinationAmount, '100');
        expect(quote.destinationCurrency, 'GBP');
      },
    );

    test('returns safe defaults on empty payload', () {
      final empty = TransferQuote.fromJson(const {});
      expect(empty.hasExecutableToken, isFalse);
      expect(empty.token, '');
      expect(empty.destinationAmount, '-');
      expect(empty.fee, '0.00');
      expect(empty.fxRate, '1.00');
    });
  });

  group('Row models fromJson', () {
    test('WalletRow parses full and minimal payloads', () {
      final full = WalletRow.fromJson({
        'id': 'w1',
        'user_id': 'u1',
        'kind': 'external',
        'due_wallet_id': 'dw_1',
        'address': '0xabc',
        'network_family': 'starknet',
        'is_primary': true,
        'created_at': '2026-01-01T00:00:00Z',
      });
      expect(full.id, 'w1');
      expect(full.kind, 'external');
      expect(full.dueWalletId, 'dw_1');
      expect(full.networkFamily, 'starknet');
      expect(full.isPrimary, isTrue);

      final minimal = WalletRow.fromJson(const {});
      expect(minimal.kind, 'due_vault');
      expect(minimal.networkFamily, 'evm');
      expect(minimal.isPrimary, isFalse);
    });

    test('VirtualAccountRow handles Map details and non-Map details', () {
      final withDetails = VirtualAccountRow.fromJson({
        'id': 'va1',
        'user_id': 'u1',
        'due_va_key': 'k1',
        'schema_in': 'bank_us',
        'currency_in': 'USD',
        'rail_out': 'bnb',
        'currency_out': 'USDT',
        'routing_number': '101019644',
        'account_number': '99998888',
        'is_named': true,
        'status': 'active',
        'details': {'bankName': 'JP Morgan'},
        'created_at': '2026-01-01T00:00:00Z',
      });
      expect(withDetails.details?['bankName'], 'JP Morgan');
      expect(withDetails.isNamed, isTrue);
      expect(withDetails.status, 'active');

      final badDetails = VirtualAccountRow.fromJson({'details': 'bad'});
      expect(badDetails.details, isNull);
      expect(badDetails.status, 'pending');
    });

    test('RecipientRow defaults isActive true unless explicitly false', () {
      expect(RecipientRow.fromJson(const {}).isActive, isTrue);
      expect(RecipientRow.fromJson({'is_active': false}).isActive, isFalse);
      expect(RecipientRow.fromJson({'is_external': true}).isExternal, isTrue);
      expect(RecipientRow.fromJson({'details': []}).details, isEmpty);
    });

    test('TransferRow parses string and numeric amounts safely', () {
      final tx = TransferRow.fromJson({
        'id': 't1',
        'user_id': 'u1',
        'due_transfer_id': 'tf_1',
        'direction': 'in',
        'amount': '1250.75',
        'currency': 'USD',
        'status': 'completed',
        'fx_rate': '1.085',
        'fee': 2.5,
        'app_fee': '0.50',
        'usd_equivalent': '1250.75',
        'description': 'Invoice 42',
        'counterparty': 'Acme Corp',
        'category': 'payout',
        'created_at': '2026-01-01T12:00:00Z',
      });
      expect(tx.amount, 1250.75);
      expect(tx.fxRate, 1.085);
      expect(tx.fee, 2.5);
      expect(tx.appFee, 0.5);
      expect(tx.usdEquivalent, 1250.75);

      final malformed = TransferRow.fromJson({
        'amount': 'bad',
        'fee': null,
        'fx_rate': 'NaN',
      });
      expect(malformed.amount, 0);
      expect(malformed.fee, 0);
      expect(malformed.fxRate!.isNaN, isTrue);
    });
  });

  group('Onboarding & Compliance models fromJson', () {
    test('OnboardingStatus and OnboardingAccountResponse parse defaults', () {
      final status = OnboardingStatus.fromJson({
        'due_account_id': 'acct_1',
        'kyc_status': 'approved',
        'tos_status': 'accepted',
        'open_tasks_count': 2,
      });
      expect(status.dueAccountId, 'acct_1');
      expect(status.openTasksCount, 2);

      final empty = OnboardingStatus.fromJson(const {});
      expect(empty.dueAccountId, isNull);
      expect(empty.kycStatus, 'not_started');
      expect(empty.tosStatus, 'pending');
      expect(empty.openTasksCount, 0);

      final account = OnboardingAccountResponse.fromJson({
        'due_account_id': 'acct_2',
        'tos_url': 'https://example.com/tos',
        'kyc_url': 'https://example.com/kyc',
      });
      expect(account.dueAccountId, 'acct_2');
      expect(account.tosUrl, 'https://example.com/tos');
      expect(account.kycUrl, 'https://example.com/kyc');
    });

    test('ComplianceTasksResponse ignores non-map list elements', () {
      final parsed = ComplianceTasksResponse.fromJson({
        'tasks': [
          {
            'submission_id': 'sub_1',
            'kind': 'rfi',
            'is_video_id': true,
            'attempt_number': 2,
            'status': 'action_required',
          },
          'bad-entry',
          null,
        ],
        'endorsements': [
          {'code': 'usd_pr_bank_v1', 'status': 'approved'},
          42,
        ],
      });
      expect(parsed.tasks, hasLength(1));
      expect(parsed.tasks.first.submissionId, 'sub_1');
      expect(parsed.tasks.first.isVideoId, isTrue);
      expect(parsed.tasks.first.attemptNumber, 2);
      expect(parsed.endorsements, hasLength(1));
      expect(parsed.endorsements.first.code, 'usd_pr_bank_v1');
    });

    test('EndorsementRequestResponse parses open_submission_id', () {
      final res = EndorsementRequestResponse.fromJson({
        'code': 'eur_va_named_v1',
        'status': 'pending',
        'open_submission_id': 'sub_eur_1',
      });
      expect(res.code, 'eur_va_named_v1');
      expect(res.status, 'pending');
      expect(res.openSubmissionId, 'sub_eur_1');
    });
  });
}
