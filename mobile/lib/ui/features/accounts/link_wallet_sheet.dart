import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/fl_widgets.dart';
import '../../state/app_state.dart';

class LinkExternalWalletSheet extends StatefulWidget {
  const LinkExternalWalletSheet({super.key});

  @override
  State<LinkExternalWalletSheet> createState() =>
      _LinkExternalWalletSheetState();
}

class _LinkExternalWalletSheetState extends State<LinkExternalWalletSheet> {
  final _addressCtrl = TextEditingController();
  String _networkFamily = 'evm';
  bool _setPrimary = false;
  bool _submitting = false;
  String? _error;

  @override
  void dispose() {
    _addressCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final fl = context.fl;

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
            'Link External Wallet',
            style: TextStyle(
              fontSize: 20,
              fontWeight: FontWeight.w800,
              color: fl.ink,
            ),
          ),
          const SizedBox(height: 6),
          Text(
            'Connect your own EVM or Starknet wallet address.',
            style: TextStyle(fontSize: 13, color: fl.muted),
          ),
          const SizedBox(height: 16),
          if (_error != null) ...[
            FlErrorBanner(message: _error!),
            const SizedBox(height: 12),
          ],
          DropdownButtonFormField<String>(
            initialValue: _networkFamily,
            decoration: const InputDecoration(labelText: 'Network'),
            items: const [
              DropdownMenuItem(
                value: 'evm',
                child: Text('EVM (Base / BNB / Ethereum)'),
              ),
              DropdownMenuItem(value: 'starknet', child: Text('Starknet')),
            ],
            onChanged: (v) => setState(() => _networkFamily = v ?? 'evm'),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _addressCtrl,
            decoration: const InputDecoration(
              labelText: 'Wallet Address',
              hintText: '0x...',
            ),
            autocorrect: false,
            enableSuggestions: false,
          ),
          const SizedBox(height: 8),
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            title: Text(
              'Set as primary wallet',
              style: TextStyle(
                fontSize: 14,
                fontWeight: FontWeight.w600,
                color: fl.ink,
              ),
            ),
            value: _setPrimary,
            onChanged: (v) => setState(() => _setPrimary = v),
          ),
          const SizedBox(height: 12),
          FlPillButton(
            label: 'Link Wallet',
            loading: _submitting,
            expand: true,
            onPressed: _submit,
          ),
        ],
      ),
    );
  }

  Future<void> _submit() async {
    final address = _addressCtrl.text.trim();
    if (address.isEmpty) {
      setState(() => _error = 'Enter a wallet address.');
      return;
    }

    setState(() {
      _submitting = true;
      _error = null;
    });

    try {
      final state = context.read<AppState>();
      await state.api.linkExternalWallet(
        address: address,
        networkFamily: _networkFamily,
        setPrimary: _setPrimary,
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
