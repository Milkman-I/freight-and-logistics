import 'package:fandl_mobile/ui/core/theme/fl_colors.dart';
import 'package:fandl_mobile/ui/core/theme/fl_theme.dart';
import 'package:fandl_mobile/ui/core/widgets/fl_flag_avatar.dart';
import 'package:fandl_mobile/ui/core/widgets/fl_widgets.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../view_models/send_view_model.dart';

class SendView extends StatefulWidget {
  const SendView({super.key, required this.viewModel});

  final SendViewModel viewModel;

  @override
  State<SendView> createState() => _SendViewState();
}

class _SendViewState extends State<SendView> {
  final _amountCtrl = TextEditingController(text: '100');
  final _noteCtrl = TextEditingController();

  String? _selectedRecipientId;
  String? _selectedWalletId;

  @override
  void initState() {
    super.initState();
    Future.microtask(() => widget.viewModel.load());
  }

  @override
  void dispose() {
    _amountCtrl.dispose();
    _noteCtrl.dispose();
    super.dispose();
  }

  Future<void> _showAddRecipientSheet() async {
    final labelCtrl = TextEditingController();
    final addressCtrl = TextEditingController();
    var schema = 'base';

    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (ctx) {
        return StatefulBuilder(
          builder: (ctx, setSheetState) {
            return Padding(
              padding: EdgeInsets.fromLTRB(20, 8, 20, MediaQuery.viewInsetsOf(ctx).bottom + 24),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const Text(
                    'Add Recipient',
                    style: TextStyle(fontSize: 18, fontWeight: FontWeight.w800),
                  ),
                  const SizedBox(height: 14),
                  TextField(
                    controller: labelCtrl,
                    decoration: const InputDecoration(
                      labelText: 'Recipient label',
                      hintText: 'Carrier Wallet / EU Vendor',
                    ),
                  ),
                  const SizedBox(height: 12),
                  DropdownButtonFormField<String>(
                    initialValue: schema,
                    decoration: const InputDecoration(labelText: 'Rail / Schema'),
                    items: const [
                      DropdownMenuItem(value: 'base', child: Text('Base (USDC / EURC)')),
                      DropdownMenuItem(value: 'ethereum', child: Text('Ethereum (0x)')),
                    ],
                    onChanged: (v) {
                      if (v != null) setSheetState(() => schema = v);
                    },
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: addressCtrl,
                    style: FlTheme.mono(fontSize: 13),
                    decoration: const InputDecoration(
                      labelText: 'Wallet address',
                      hintText: '0x...',
                    ),
                  ),
                  const SizedBox(height: 18),
                  FilledButton(
                    onPressed: () async {
                      if (labelCtrl.text.trim().isEmpty || addressCtrl.text.trim().isEmpty) {
                        return;
                      }
                      final ok = await widget.viewModel.addRecipient(
                        label: labelCtrl.text,
                        schema: schema,
                        details: {'address': addressCtrl.text.trim()},
                      );
                      if (ok && ctx.mounted) Navigator.pop(ctx);
                    },
                    child: const Text('SAVE RECIPIENT'),
                  ),
                ],
              ),
            );
          },
        );
      },
    );

    labelCtrl.dispose();
    addressCtrl.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final c = FlColors.of(context);

    return Scaffold(
      appBar: AppBar(
        title: const Text('Send & Payouts'),
        actions: [
          TextButton.icon(
            onPressed: _showAddRecipientSheet,
            icon: const Icon(Icons.person_add_alt_1_outlined, size: 18),
            label: const Text('Add'),
          ),
        ],
      ),
      body: ListenableBuilder(
        listenable: widget.viewModel,
        builder: (context, _) {
          final vm = widget.viewModel;
          if (_selectedWalletId == null && vm.wallets.isNotEmpty) {
            _selectedWalletId = vm.wallets.first.id;
          }
          if (_selectedRecipientId == null && vm.recipients.isNotEmpty) {
            _selectedRecipientId = vm.recipients.first.id;
          }

          return RefreshIndicator(
            onRefresh: vm.load,
            child: ListView(
              padding: const EdgeInsets.fromLTRB(16, 8, 16, 32),
              children: [
                if (vm.error != null) ...[
                  FlNoticeBanner(message: vm.error!),
                  const SizedBox(height: 14),
                ],
                if (vm.success != null) ...[
                  FlNoticeBanner(message: vm.success!, kind: FlNoticeKind.success),
                  const SizedBox(height: 14),
                ],
                if (vm.wallets.isEmpty)
                  const FlEmptyState(
                    icon: Icons.account_balance_wallet_outlined,
                    illustration: 'transfer_money',
                    title: 'No source wallet available',
                    subtitle: 'Complete onboarding and create a wallet in the Account tab first.',
                  )
                else ...[
                  FlCard(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        DropdownButtonFormField<String>(
                          initialValue: _selectedWalletId,
                          decoration: const InputDecoration(labelText: 'From wallet'),
                          items: [
                            for (final w in vm.wallets)
                              DropdownMenuItem(
                                value: w.id,
                                child: Text('${w.kind} · ${w.shortAddress}'),
                              ),
                          ],
                          onChanged: (v) => setState(() => _selectedWalletId = v),
                        ),
                        const SizedBox(height: 12),
                        if (vm.recipients.isEmpty)
                          Container(
                            padding: const EdgeInsets.all(14),
                            decoration: BoxDecoration(
                              color: c.fog,
                              borderRadius: BorderRadius.circular(16),
                              border: Border.all(color: c.line),
                            ),
                            child: Row(
                              children: [
                                Icon(Icons.person_outline_rounded, size: 20, color: c.muted),
                                const SizedBox(width: 10),
                                Expanded(
                                  child: Text(
                                    'No saved recipients yet.',
                                    style: TextStyle(fontSize: 13, color: c.muted),
                                  ),
                                ),
                                OutlinedButton.icon(
                                  onPressed: _showAddRecipientSheet,
                                  icon: const Icon(Icons.add_rounded, size: 16),
                                  label: const Text('Add your first recipient'),
                                ),
                              ],
                            ),
                          )
                        else
                          DropdownButtonFormField<String>(
                            initialValue: _selectedRecipientId,
                            decoration: const InputDecoration(labelText: 'To recipient'),
                            items: [
                              for (final r in vm.recipients)
                                DropdownMenuItem(
                                  value: r.id,
                                  child: Text('${r.label} (${r.schema})'),
                                ),
                            ],
                            onChanged: (v) => setState(() => _selectedRecipientId = v),
                          ),
                        const SizedBox(height: 12),
                        TextField(
                          controller: _amountCtrl,
                          onChanged: (_) => setState(() {}),
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                          style: FlTheme.mono(fontSize: 28, fontWeight: FontWeight.w800),
                          decoration: const InputDecoration(
                            labelText: 'Amount (USDC)',
                            prefixText: r'$ ',
                            suffixIcon: Padding(
                              padding: EdgeInsets.all(10),
                              child: FlFlagAvatar(code: 'USD', size: 24),
                            ),
                          ),
                        ),
                        const SizedBox(height: 10),
                        Wrap(
                          spacing: 8,
                          runSpacing: 6,
                          children: [
                            for (final preset in const ['50', '100', '250', '500', '1000'])
                              ChoiceChip(
                                label: Text('\$$preset'),
                                selected: _amountCtrl.text.trim() == preset,
                                onSelected: (_) {
                                  HapticFeedback.selectionClick();
                                  setState(() => _amountCtrl.text = preset);
                                },
                              ),
                          ],
                        ),
                        const SizedBox(height: 12),
                        TextField(
                          controller: _noteCtrl,
                          decoration: const InputDecoration(
                            labelText: 'Reference / Description (optional)',
                            hintText: 'Invoice #1042',
                          ),
                        ),
                        const SizedBox(height: 16),
                        OutlinedButton(
                          onPressed: vm.isLoading
                              ? null
                              : () {
                                  final rec = vm.recipients
                                      .where((r) => r.id == _selectedRecipientId)
                                      .firstOrNull;
                                  final dstRail = (rec != null && rec.schema.isNotEmpty)
                                      ? rec.schema
                                      : 'base';
                                  vm.fetchQuote(
                                    sourceCurrency: 'USDC',
                                    sourceRail: 'base',
                                    destinationCurrency: 'USDC',
                                    destinationRail: dstRail,
                                    amount: _amountCtrl.text,
                                  );
                                },
                          child: vm.isLoading
                              ? const SizedBox(
                                  width: 18,
                                  height: 18,
                                  child: CircularProgressIndicator(strokeWidth: 2),
                                )
                              : const Text('GET LIVE QUOTE'),
                        ),
                      ],
                    ),
                  ),
                  if (vm.quote != null) ...[
                    const SizedBox(height: 16),
                    FlCard(
                      color: c.spring,
                      borderColor: c.moss.withValues(alpha: 0.35),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Text(
                                'LOCKED QUOTE',
                                style: TextStyle(
                                  fontSize: 11,
                                  fontWeight: FontWeight.w800,
                                  letterSpacing: 1.0,
                                  color: c.moss,
                                ),
                              ),
                              const FlStatusPill(
                                label: '0% F&L Markup',
                                tone: FlNoticeKind.success,
                              ),
                            ],
                          ),
                          const SizedBox(height: 12),
                          _QuoteRow(label: 'Source', value: '${vm.quote!.sourceAmount} USDC'),
                          _QuoteRow(label: 'Rate', value: vm.quote!.fxRate),
                          _QuoteRow(label: 'Rail Fee', value: vm.quote!.feeAmount),
                          const Padding(
                            padding: EdgeInsets.symmetric(vertical: 6),
                            child: Divider(),
                          ),
                          _QuoteRow(
                            label: 'Recipient receives',
                            value: '${vm.quote!.destinationAmount} USDC',
                            highlight: true,
                          ),
                          const SizedBox(height: 14),
                          FilledButton(
                            onPressed:
                                vm.isSending ||
                                    _selectedRecipientId == null ||
                                    _selectedWalletId == null
                                ? null
                                : () => vm.sendTransfer(
                                    recipientId: _selectedRecipientId!,
                                    walletId: _selectedWalletId!,
                                    description: _noteCtrl.text.trim().isEmpty
                                        ? 'F&L Mobile Transfer'
                                        : _noteCtrl.text.trim(),
                                  ),
                            child: vm.isSending
                                ? const SizedBox(
                                    width: 18,
                                    height: 18,
                                    child: CircularProgressIndicator(strokeWidth: 2),
                                  )
                                : const Text('CONFIRM & SEND'),
                          ),
                        ],
                      ),
                    ),
                  ],
                ],
              ],
            ),
          );
        },
      ),
    );
  }
}

class _QuoteRow extends StatelessWidget {
  const _QuoteRow({required this.label, required this.value, this.highlight = false});

  final String label;
  final String value;
  final bool highlight;

  @override
  Widget build(BuildContext context) {
    final c = FlColors.of(context);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(
            label,
            style: TextStyle(
              fontSize: highlight ? 14 : 13,
              fontWeight: highlight ? FontWeight.w700 : FontWeight.w500,
              color: highlight ? c.ink : c.muted,
            ),
          ),
          Text(
            value,
            style: FlTheme.mono(
              fontSize: highlight ? 16 : 13,
              fontWeight: highlight ? FontWeight.w800 : FontWeight.w600,
              color: c.ink,
            ),
          ),
        ],
      ),
    );
  }
}
