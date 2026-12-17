import 'package:flutter/material.dart';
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
  bool _quoting = false;
  bool _sending = false;
  String? _error;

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
      setState(() => _error = 'Enter a valid amount and select a recipient.');
      return;
    }

    setState(() {
      _quoting = true;
      _error = null;
    });

    try {
      final state = context.read<AppState>();
      final rail = BankRailRegistry.bySchema(_recipient!.schema);
      final destCurrency = (_recipient!.details['currency']?.toString() ??
              rail.currencies.first)
          .toUpperCase();
      final destRail = _recipient!.schema.replaceFirst('bank_', '');

      final quote = await state.api.quoteTransfer(
        sourceRail: state.runtimeConfig?.defaultSettlementRail ?? 'bsc',
        sourceCurrency: 'USDT',
        sourceAmount: amount.toStringAsFixed(2),
        destRail: destRail,
        destCurrency: destCurrency,
      );
      if (mounted) setState(() => _quote = quote);
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _quoting = false);
    }
  }

  Future<void> _send() async {
    final token = _quote?['token']?.toString() ?? _quote?['quote_token']?.toString();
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
      final externalId = 'mob_${DateTime.now().millisecondsSinceEpoch}';
      await state.api.createTransfer(
        quoteToken: token,
        recipientId: _recipient!.id,
        sourceWalletId: _wallet?.id,
        memo: _memoCtrl.text.trim(),
        externalId: externalId,
      );
      await state.refreshDashboard(sync: true);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Transfer submitted!')),
        );
        Navigator.pop(context);
      }
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();
    final fl = context.fl;
    final walletUsd =
        _wallet != null ? (state.walletUsdBalances[_wallet!.id] ?? 0) : 0.0;

    return Scaffold(
      appBar: AppBar(title: const Text('Send Transfer')),
      body: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          if (_error != null) ...[
            FlCard(
              backgroundColor: fl.danger.withValues(alpha: 0.1),
              padding: const EdgeInsets.all(12),
              child: Text(_error!, style: TextStyle(color: fl.danger)),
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
                              'USDT (${w.networkFamily.toUpperCase()}) • \$${(state.walletUsdBalances[w.id] ?? 0).toStringAsFixed(2)}',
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
                    }),
                  ),
              ],
            ),
          ),
          const SizedBox(height: 14),
          TextField(
            controller: _amountCtrl,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            style: TextStyle(
              fontSize: 28,
              fontWeight: FontWeight.w800,
              color: fl.ink,
              fontFeatures: const [FontFeature.tabularFigures()],
            ),
            decoration: const InputDecoration(
              labelText: 'Amount (USDT)',
              hintText: '0.00',
            ),
            onChanged: (_) => setState(() => _quote = null),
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
            FlCard(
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
                    value: '${_quote!['fee'] ?? _quote!['total_fee'] ?? '0.00'}',
                  ),
                  _QuoteRow(
                    label: 'Exchange rate',
                    value: '${_quote!['fx_rate'] ?? _quote!['rate'] ?? '1.00'}',
                  ),
                ],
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
              onPressed: _send,
            ),
        ],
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
