import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../../banks/bank_rail.dart';
import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/fl_widgets.dart';
import '../../../data/models/money_models.dart';
import '../../state/app_state.dart';

class OpenVirtualAccountSheet extends StatefulWidget {
  const OpenVirtualAccountSheet({super.key});

  @override
  State<OpenVirtualAccountSheet> createState() =>
      _OpenVirtualAccountSheetState();
}

class _OpenVirtualAccountSheetState extends State<OpenVirtualAccountSheet> {
  AvailableBankChannel? _selected;
  bool _submitting = false;
  String? _error;

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();
    final fl = context.fl;
    final channels = state.availableChannels;

    return Padding(
      padding: EdgeInsets.fromLTRB(
        20,
        20,
        20,
        20 + MediaQuery.of(context).viewInsets.bottom,
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            'Open Virtual Account',
            style: TextStyle(
              fontSize: 20,
              fontWeight: FontWeight.w800,
              color: fl.ink,
            ),
          ),
          const SizedBox(height: 6),
          Text(
            'Select a currency rail to provision a virtual bank account.',
            style: TextStyle(fontSize: 13, color: fl.muted),
          ),
          const SizedBox(height: 16),
          if (_error != null) ...[
            FlCard(
              backgroundColor: fl.danger.withValues(alpha: 0.1),
              padding: const EdgeInsets.all(12),
              child: Text(_error!, style: TextStyle(color: fl.danger)),
            ),
            const SizedBox(height: 12),
          ],
          if (channels.isEmpty)
            FlCard(
              child: Text(
                'No virtual account rails are currently unlocked for this account. Check Compliance & RFIs.',
                style: TextStyle(color: fl.muted),
              ),
            )
          else
            DropdownButtonFormField<AvailableBankChannel>(
              initialValue: _selected ?? channels.first,
              decoration: const InputDecoration(labelText: 'Bank Rail'),
              items: channels.map((ch) {
                final rail = BankRailRegistry.bySchema(ch.schemaIn);
                return DropdownMenuItem(
                  value: ch,
                  child: Text('${ch.currencyIn} · ${rail.railLabel}'),
                );
              }).toList(),
              onChanged: (v) => setState(() => _selected = v),
            ),
          const SizedBox(height: 20),
          FlPillButton(
            label: 'Create Virtual Account',
            loading: _submitting,
            expand: true,
            onPressed: channels.isEmpty ? null : () => _submit(state),
          ),
        ],
      ),
    );
  }

  Future<void> _submit(AppState state) async {
    final wallet = state.primaryWallet;
    final channel = _selected ?? state.availableChannels.firstOrNull;
    if (wallet == null) {
      setState(() => _error = 'Create a Vault wallet first.');
      return;
    }
    if (channel == null) return;

    setState(() {
      _submitting = true;
      _error = null;
    });

    try {
      await state.api.createVirtualAccount(
        walletId: wallet.id,
        schemaIn: channel.schemaIn,
        currencyIn: channel.currencyIn,
        currencyOut: channel.currencyOut,
      );
      await state.refreshDashboard(sync: true);
      if (mounted) Navigator.pop(context);
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }
}
