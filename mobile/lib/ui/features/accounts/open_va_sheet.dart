import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../../banks/bank_rail.dart';
import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/fl_widgets.dart';
import '../../../data/models/money_models.dart';
import '../../../data/services/api_client.dart';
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
  bool _requestingEndorsement = false;
  String? _error;
  List<String> _missingEndorsements = const [];

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();
    final fl = context.fl;
    final channels = state.availableChannels;
    final activeChannel = _selected != null && channels.contains(_selected)
        ? _selected
        : channels.firstOrNull;
    final approvedCodes = {
      for (final e in state.compliance?.endorsements ?? const [])
        if (e.status == 'approved') e.code,
    };
    final isBusiness = state.onboarding?.accountType == 'business';
    final isSepaEur =
        activeChannel?.schemaIn == 'bank_sepa' &&
        activeChannel?.currencyIn == 'EUR';
    final requiredCodes = {
      ...?activeChannel?.endorsementsRequired,
      if (isBusiness && isSepaEur) 'eur_va_named_v1',
    };
    final unapprovedForSelected = requiredCodes
        .where((c) => !approvedCodes.contains(c))
        .toList();
    final optionalNamedEurAvailable =
        isSepaEur && !isBusiness && !approvedCodes.contains('eur_va_named_v1');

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
              backgroundColor: _missingEndorsements.isNotEmpty
                  ? fl.warning.withValues(alpha: 0.12)
                  : fl.danger.withValues(alpha: 0.1),
              padding: const EdgeInsets.all(12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                    _error!,
                    style: TextStyle(
                      color: _missingEndorsements.isNotEmpty
                          ? fl.ink
                          : fl.danger,
                      fontSize: 13,
                    ),
                  ),
                  if (_missingEndorsements.isNotEmpty) ...[
                    const SizedBox(height: 10),
                    FlPillButton(
                      label: 'Request Endorsement',
                      icon: Icons.open_in_new_rounded,
                      loading: _requestingEndorsement,
                      height: 44,
                      expand: true,
                      onPressed: () => _requestEndorsement(
                        state,
                        _missingEndorsements.first,
                      ),
                    ),
                  ],
                ],
              ),
            ),
            const SizedBox(height: 12),
          ],
          if (channels.isEmpty)
            FlCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'No virtual account rails are currently unlocked for this account. Check Compliance & RFIs.',
                    style: TextStyle(color: fl.muted, fontSize: 13),
                  ),
                  const SizedBox(height: 10),
                  TextButton.icon(
                    onPressed: () => state.refreshDashboard(sync: true),
                    icon: const Icon(Icons.refresh_rounded, size: 16),
                    label: const Text('Refresh Rails'),
                  ),
                ],
              ),
            )
          else ...[
            DropdownButtonFormField<AvailableBankChannel>(
              key: ValueKey('va_rail_${channels.length}'),
              isExpanded: true,
              initialValue: activeChannel,
              decoration: const InputDecoration(labelText: 'Bank Rail'),
              items: channels.map((ch) {
                final rail = BankRailRegistry.bySchema(ch.schemaIn);
                return DropdownMenuItem(
                  value: ch,
                  child: Row(
                    children: [
                      CurrencyFlagSvg(currency: ch.currencyIn, size: 20),
                      const SizedBox(width: 8),
                      RailIconSvg(railOrSchema: ch.schemaIn, size: 20),
                      const SizedBox(width: 8),
                      Flexible(
                        child: Text(
                          '${ch.currencyIn} · ${rail.railLabel}',
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                    ],
                  ),
                );
              }).toList(),
              onChanged: (v) => setState(() {
                _selected = v;
                _error = null;
                _missingEndorsements = const [];
              }),
            ),
            if (unapprovedForSelected.isNotEmpty) ...[
              const SizedBox(height: 10),
              FlErrorBanner(
                isWarning: true,
                message:
                    'Requires endorsement: ${unapprovedForSelected.join(', ')}',
                actionLabel: 'Request',
                onAction: _requestingEndorsement
                    ? null
                    : () => _requestEndorsement(
                        state,
                        unapprovedForSelected.first,
                      ),
              ),
            ] else if (optionalNamedEurAvailable) ...[
              const SizedBox(height: 10),
              FlErrorBanner(
                isWarning: true,
                message: 'Optional: request eur_va_named_v1 to unlock a named EUR IBAN.',
                actionLabel: 'Request',
                onAction: _requestingEndorsement
                    ? null
                    : () => _requestEndorsement(state, 'eur_va_named_v1'),
              ),
            ],
          ],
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
      _missingEndorsements = const [];
    });

    try {
      await state.api.createVirtualAccount(
        walletId: wallet.id,
        schemaIn: channel.schemaIn,
        currencyIn: channel.currencyIn,
        currencyOut: channel.currencyOut,
        railOut: wallet.networkFamily == 'starknet'
            ? 'starknet'
            : state.settlementRail,
      );
      await state.refreshDashboard(sync: true);
      if (mounted) Navigator.pop(context);
    } on ApiException catch (e) {
      if (!mounted) return;
      if (e.code == 'endorsement_required') {
        final rawMissing = e.fields?['missing_endorsements'];
        final missing = rawMissing is List
            ? rawMissing.map((x) => x.toString()).toList()
            : channel.endorsementsRequired;
        setState(() {
          _error = e.message;
          _missingEndorsements = missing;
        });
      } else {
        setState(() => _error = e.toString());
      }
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  Future<void> _requestEndorsement(AppState state, String code) async {
    setState(() => _requestingEndorsement = true);
    try {
      final result = await state.requestEndorsementWithLink(code);
      if (result.verificationUrl != null &&
          result.verificationUrl!.isNotEmpty) {
        await launchUrl(
          Uri.parse(result.verificationUrl!),
          mode: LaunchMode.externalApplication,
        );
      }
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              result.verificationUrl != null
                  ? 'Complete the $code verification in your browser.'
                  : 'Endorsement $code requested (${result.response.status}).',
            ),
          ),
        );
        Navigator.pop(context);
      }
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _requestingEndorsement = false);
    }
  }
}
