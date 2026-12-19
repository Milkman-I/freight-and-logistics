import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../../banks/bank_rail.dart';
import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/fl_widgets.dart';
import '../../../data/models/money_models.dart';
import '../../state/app_state.dart';

class SendTransferScreen extends StatefulWidget {
  const SendTransferScreen({super.key});

  @override
  State<SendTransferScreen> createState() => _SendTransferScreenState();
}

class _SendTransferScreenState extends State<SendTransferScreen> {
  final _amountCtrl = TextEditingController();
  final _memoCtrl = TextEditingController();

  WalletRow? _wallet;
  RecipientRow? _recipient;
  Map<String, dynamic>? _quote;
  String? _quoteExternalId;
  bool _quoting = false;
  bool _sending = false;
  int _shakeKey = 0;
  String? _error;

  void _triggerError(String message) {
    setState(() {
      _error = message;
      _shakeKey++;
    });
  }

  @override
  void initState() {
    super.initState();
    final state = context.read<AppState>();
    _wallet = state.primaryWallet;
    if (state.recipients.isNotEmpty) {
      _recipient = state.recipients.first;
    }
  }

  @override
  void dispose() {
    _amountCtrl.dispose();
    _memoCtrl.dispose();
    super.dispose();
  }

  Future<void> _fetchQuote() async {
    final amount = double.tryParse(_amountCtrl.text.trim());
    if (amount == null || amount <= 0 || _recipient == null) {
      _triggerError('Enter a valid amount and select a recipient.');
      return;
    }

    setState(() {
      _quoting = true;
      _error = null;
    });

    try {
      final state = context.read<AppState>();
      final recSchema = _recipient!.schema;
      final rail = BankRailRegistry.bySchema(recSchema);
      final recCurrency = _recipient!.details['currency']
          ?.toString()
          .toUpperCase();

      final matchedWithdrawal =
          state.withdrawalChannels
              .where(
                (w) =>
                    w.schemas.contains(recSchema) &&
                    (recCurrency == null ||
                        recCurrency.isEmpty ||
                        w.currency == recCurrency),
              )
              .firstOrNull ??
          state.withdrawalChannels
              .where((w) => w.schemas.contains(recSchema))
              .firstOrNull;
      final matchedBank = state.availableChannels
          .where((c) => c.schemaIn == recSchema)
          .firstOrNull;

      final destCurrency =
          (matchedWithdrawal?.currency ??
                  recCurrency ??
                  matchedBank?.currencyIn ??
                  rail.currencies.first)
              .toUpperCase();
      final destRail =
          matchedWithdrawal?.rail ??
          matchedBank?.rail ??
          recSchema.replaceFirst('bank_', '');

      final sourceRail = _wallet?.networkFamily == 'starknet'
          ? 'starknet'
          : state.settlementRail;
      final sourceCurrency = state.settlementCurrency;

      final quote = await state.api.quoteTransfer(
        sourceRail: sourceRail,
        sourceCurrency: sourceCurrency,
        sourceAmount: amount.toStringAsFixed(2),
        destRail: destRail,
        destCurrency: destCurrency,
      );
      if (mounted) {
        setState(() {
          _quote = quote;
          _quoteExternalId = 'mob_${DateTime.now().millisecondsSinceEpoch}';
        });
      }
    } catch (e) {
      if (mounted) _triggerError(e.toString());
    } finally {
      if (mounted) setState(() => _quoting = false);
    }
  }

  Future<void> _confirmAndSend() async {
    final token =
        _quote?['token']?.toString() ?? _quote?['quote_token']?.toString();
    if (token == null || token.isEmpty || _recipient == null) {
      setState(() => _error = 'Get a quote first before sending.');
      return;
    }

    final fl = context.fl;
    final confirmed = await showModalBottomSheet<bool>(
      context: context,
      builder: (ctx) => Padding(
        padding: const EdgeInsets.fromLTRB(20, 4, 20, 24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              'Confirm Transfer',
              style: TextStyle(
                fontSize: 20,
                fontWeight: FontWeight.w800,
                color: fl.ink,
              ),
            ),
            const SizedBox(height: 6),
            Text(
              'Please review the details carefully before sending.',
              style: TextStyle(fontSize: 13, color: fl.muted),
            ),
            const SizedBox(height: 16),
            FlCard(
              child: Column(
                children: [
                  _QuoteRow(label: 'Recipient', value: _recipient!.label),
                  const Divider(height: 16),
                  _QuoteRow(
                    label: 'You send',
                    value:
                        '${_amountCtrl.text.trim()} ${context.read<AppState>().settlementCurrency}',
                  ),
                  _QuoteRow(
                    label: 'Recipient receives',
                    value:
                        '${_quote!['destination']?['amount'] ?? _quote!['amount_out'] ?? '-'} ${_quote!['destination']?['currency'] ?? ''}',
                  ),
                  _QuoteRow(label: 'Fee', value: _quoteFeeDisplay(_quote!)),
                  _QuoteRow(label: 'Rate', value: _quoteRateDisplay(_quote!)),
                ],
              ),
            ),
            const SizedBox(height: 18),
            FlPillButton(
              label: 'Confirm & Send',
              expand: true,
              onPressed: () => Navigator.pop(ctx, true),
            ),
            const SizedBox(height: 8),
            TextButton(
              onPressed: () => Navigator.pop(ctx, false),
              child: Text('Cancel', style: TextStyle(color: fl.muted)),
            ),
          ],
        ),
      ),
    );
    if (confirmed == true) {
      await _send();
    }
  }

  Future<void> _send() async {
    final token =
        _quote?['token']?.toString() ?? _quote?['quote_token']?.toString();
    if (token == null || token.isEmpty || _recipient == null) {
      setState(() => _error = 'Get a quote first before sending.');
      return;
    }

    setState(() {
      _sending = true;
      _error = null;
    });

    try {
      final state = context.read<AppState>();
      final externalId =
          _quoteExternalId ?? 'mob_${DateTime.now().millisecondsSinceEpoch}';
      await state.api.createTransfer(
        quoteToken: token,
        recipientId: _recipient!.id,
        sourceWalletId: _wallet?.id,
        memo: _memoCtrl.text.trim(),
        externalId: externalId,
      );
      await state.refreshDashboard(sync: true);
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(const SnackBar(content: Text('Transfer submitted!')));
        Navigator.pop(context);
      }
    } catch (e) {
      if (mounted) _triggerError(e.toString());
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  String _quoteFeeDisplay(Map<String, dynamic> quote) {
    final src = quote['source'];
    final dst = quote['destination'];
    final srcFee = src is Map ? (src['totalFee'] ?? src['fee']) : null;
    final dstFee = dst is Map ? (dst['totalFee'] ?? dst['fee']) : null;
    final fee =
        quote['totalFee'] ??
        quote['fee'] ??
        quote['total_fee'] ??
        srcFee ??
        dstFee;
    return fee?.toString() ?? '0.00';
  }

  String _quoteRateDisplay(Map<String, dynamic> quote) {
    final rate = quote['fxRate'] ?? quote['fx_rate'] ?? quote['rate'];
    return rate?.toString() ?? '1.00';
  }

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();
    final fl = context.fl;
    final walletUsd = _wallet != null
        ? (state.walletUsdBalances[_wallet!.id] ?? 0)
        : 0.0;

    return Scaffold(
      appBar: AppBar(title: const Text('Send Transfer')),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 620),
          child: ListView(
            padding: const EdgeInsets.all(20),
            children: [
              Row(
                children: [
                  Expanded(
                    child: Container(
                      height: 4,
                      decoration: BoxDecoration(
                        color: fl.moss,
                        borderRadius: BorderRadius.circular(999),
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: AnimatedContainer(
                      duration: const Duration(milliseconds: 280),
                      curve: Curves.easeOutCubic,
                      height: 4,
                      decoration: BoxDecoration(
                        color: _quote != null ? fl.moss : fl.line,
                        borderRadius: BorderRadius.circular(999),
                      ),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 8),
              Text(
                _quote == null
                    ? 'Step 1 of 2 · Transfer Details'
                    : 'Step 2 of 2 · Quote & Confirm',
                style: TextStyle(
                  fontSize: 12,
                  fontWeight: FontWeight.w600,
                  color: fl.muted,
                ),
              ),
              const SizedBox(height: 16),
              if (_error != null) ...[
                FlShake(
                  shakeKey: _shakeKey,
                  haptic: false,
                  child: FlCard(
                    backgroundColor: fl.danger.withValues(alpha: 0.1),
                    padding: const EdgeInsets.all(12),
                    child: Row(
                      children: [
                        Icon(
                          Icons.error_outline_rounded,
                          color: fl.danger,
                          size: 18,
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            _error!,
                            style: TextStyle(color: fl.danger, fontSize: 13),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 14),
              ],
              FlCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'From Wallet',
                      style: TextStyle(fontSize: 12, color: fl.muted),
                    ),
                    const SizedBox(height: 6),
                    if (state.wallets.isEmpty)
                      Text(
                        'No wallet available',
                        style: TextStyle(color: fl.danger),
                      )
                    else
                      DropdownButtonFormField<WalletRow>(
                        initialValue: _wallet ?? state.wallets.first,
                        items: state.wallets
                            .map(
                              (w) => DropdownMenuItem(
                                value: w,
                                child: Text(
                                  '${state.settlementCurrency} (${w.networkFamily.toUpperCase()}) • \$${(state.walletUsdBalances[w.id] ?? 0).toStringAsFixed(2)}',
                                ),
                              ),
                            )
                            .toList(),
                        onChanged: (v) => setState(() => _wallet = v),
                      ),
                    const SizedBox(height: 6),
                    Text(
                      'Available: \$${walletUsd.toStringAsFixed(2)}',
                      style: TextStyle(fontSize: 12, color: fl.muted),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 14),
              FlCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'To Recipient',
                      style: TextStyle(fontSize: 12, color: fl.muted),
                    ),
                    const SizedBox(height: 6),
                    if (state.recipients.isEmpty)
                      Text(
                        'No saved recipients. Add one under Accounts → Recipients.',
                        style: TextStyle(color: fl.muted, fontSize: 13),
                      )
                    else
                      DropdownButtonFormField<RecipientRow>(
                        initialValue: _recipient ?? state.recipients.first,
                        items: state.recipients
                            .map(
                              (r) => DropdownMenuItem(
                                value: r,
                                child: Text('${r.label} · ${r.schema}'),
                              ),
                            )
                            .toList(),
                        onChanged: (v) => setState(() {
                          _recipient = v;
                          _quote = null;
                          _quoteExternalId = null;
                        }),
                      ),
                  ],
                ),
              ),
              const SizedBox(height: 14),
              TextField(
                controller: _amountCtrl,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                style: TextStyle(
                  fontSize: 28,
                  fontWeight: FontWeight.w800,
                  color: fl.ink,
                  fontFeatures: const [FontFeature.tabularFigures()],
                ),
                decoration: InputDecoration(
                  labelText: 'Amount (${state.settlementCurrency})',
                  hintText: '0.00',
                ),
                onChanged: (_) => setState(() {
                  _quote = null;
                  _quoteExternalId = null;
                }),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _memoCtrl,
                decoration: const InputDecoration(
                  labelText: 'Reference / Memo (optional)',
                ),
              ),
              const SizedBox(height: 16),
              if (_quote != null) ...[
                FlSlideFadeIn(
                  duration: const Duration(milliseconds: 280),
                  offsetY: 12,
                  child: FlCard(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Quote Summary',
                          style: TextStyle(
                            fontWeight: FontWeight.w700,
                            color: fl.ink,
                          ),
                        ),
                        const SizedBox(height: 10),
                        _QuoteRow(
                          label: 'Recipient receives',
                          value:
                              '${_quote!['destination']?['amount'] ?? _quote!['amount_out'] ?? '-'} ${_quote!['destination']?['currency'] ?? ''}',
                        ),
                        _QuoteRow(
                          label: 'Fee',
                          value: _quoteFeeDisplay(_quote!),
                        ),
                        _QuoteRow(
                          label: 'Exchange rate',
                          value: _quoteRateDisplay(_quote!),
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 16),
              ],
              if (_quote == null)
                FlPillButton(
                  label: 'Get Live Quote',
                  loading: _quoting,
                  expand: true,
                  onPressed: state.recipients.isEmpty ? null : _fetchQuote,
                )
              else
                FlPillButton(
                  label: 'Review & Send',
                  loading: _sending,
                  expand: true,
                  onPressed: _confirmAndSend,
                ),
            ],
          ),
        ),
      ),
    );
  }
}

class _QuoteRow extends StatelessWidget {
  const _QuoteRow({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    final fl = context.fl;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        children: [
          Text(label, style: TextStyle(color: fl.muted, fontSize: 13)),
          const Spacer(),
          Text(
            value,
            style: TextStyle(
              color: fl.ink,
              fontWeight: FontWeight.w700,
              fontSize: 13,
              fontFeatures: const [FontFeature.tabularFigures()],
            ),
          ),
        ],
      ),
    );
  }
}
