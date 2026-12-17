import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../../banks/bank_rail.dart';
import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/fl_widgets.dart';
import '../../../data/models/money_models.dart';
import '../../state/app_state.dart';
import 'open_va_sheet.dart';
import 'recipient_form_sheet.dart';

enum _AccountsTab { virtualAccounts, wallets, recipients }

class AccountsScreen extends StatefulWidget {
  const AccountsScreen({super.key});

  @override
  State<AccountsScreen> createState() => _AccountsScreenState();
}

class _AccountsScreenState extends State<AccountsScreen> {
  _AccountsTab _tab = _AccountsTab.virtualAccounts;
  final Set<String> _revealedIds = {};

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();
    final fl = context.fl;

    return Scaffold(
      appBar: AppBar(
        title: const Text('Accounts'),
      ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 4, 20, 12),
            child: SegmentedButton<_AccountsTab>(
              segments: const [
                ButtonSegment(
                  value: _AccountsTab.virtualAccounts,
                  label: Text('Virtual'),
                ),
                ButtonSegment(
                  value: _AccountsTab.wallets,
                  label: Text('Wallets'),
                ),
                ButtonSegment(
                  value: _AccountsTab.recipients,
                  label: Text('Recipients'),
                ),
              ],
              selected: {_tab},
              onSelectionChanged: (s) => setState(() => _tab = s.first),
            ),
          ),
          Expanded(
            child: RefreshIndicator(
              color: fl.ink,
              backgroundColor: fl.lime,
              onRefresh: () => state.refreshDashboard(sync: true),
              child: switch (_tab) {
                _AccountsTab.virtualAccounts => _buildVirtualAccounts(state),
                _AccountsTab.wallets => _buildWallets(state),
                _AccountsTab.recipients => _buildRecipients(state),
              },
            ),
          ),
        ],
      ),
      bottomNavigationBar: SafeArea(
        minimum: const EdgeInsets.fromLTRB(20, 8, 20, 12),
        child: switch (_tab) {
          _AccountsTab.virtualAccounts => FlPillButton(
              label: 'Open Virtual Account',
              icon: Icons.add_rounded,
              expand: true,
              onPressed: () => showModalBottomSheet<void>(
                context: context,
                isScrollControlled: true,
                builder: (_) => const OpenVirtualAccountSheet(),
              ),
            ),
          _AccountsTab.wallets => FlPillButton(
              label: 'Create Vault Wallet',
              icon: Icons.account_balance_wallet_outlined,
              expand: true,
              onPressed: () async {
                try {
                  await state.api.createVaultWallet();
                  await state.refreshDashboard(sync: true);
                } catch (e) {
                  if (context.mounted) {
                    ScaffoldMessenger.of(context).showSnackBar(
                      SnackBar(content: Text(e.toString())),
                    );
                  }
                }
              },
            ),
          _AccountsTab.recipients => FlPillButton(
              label: 'Add Recipient',
              icon: Icons.person_add_alt_1_outlined,
              expand: true,
              onPressed: () => showModalBottomSheet<void>(
                context: context,
                isScrollControlled: true,
                builder: (_) => const RecipientFormSheet(),
              ),
            ),
        },
      ),
    );
  }

  Widget _buildVirtualAccounts(AppState state) {
    final fl = context.fl;
    if (state.virtualAccounts.isEmpty) {
      return ListView(
        padding: const EdgeInsets.all(20),
        children: [
          FlCard(
            child: Text(
              'No virtual bank accounts yet. Tap "Open Virtual Account" below to create one.',
              style: TextStyle(color: fl.muted, fontSize: 14),
            ),
          ),
        ],
      );
    }

    return ListView.separated(
      padding: const EdgeInsets.fromLTRB(20, 4, 20, 20),
      itemCount: state.virtualAccounts.length,
      separatorBuilder: (_, _) => const SizedBox(height: 12),
      itemBuilder: (context, index) {
        final va = state.virtualAccounts[index];
        final rail = BankRailRegistry.bySchema(va.schemaIn);
        final revealed = _revealedIds.contains(va.id);
        final fields = rail.extractDepositFields(va);

        return FlCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          '${va.currencyIn} · ${rail.shortTitle}',
                          style: TextStyle(
                            fontSize: 16,
                            fontWeight: FontWeight.w800,
                            color: fl.ink,
                          ),
                        ),
                        Text(
                          'Settles to ${va.currencyOut} (${va.railOut.toUpperCase()})',
                          style: TextStyle(fontSize: 12, color: fl.muted),
                        ),
                      ],
                    ),
                  ),
                  StatusBadge(status: va.status),
                ],
              ),
              if (fields.isNotEmpty) ...[
                const SizedBox(height: 10),
                const Divider(),
                const SizedBox(height: 6),
                for (final f in fields)
                  CopyFieldRow(
                    label: f.label,
                    value: f.value,
                    mask: f.mask,
                    revealed: revealed,
                  ),
                const SizedBox(height: 6),
                Row(
                  children: [
                    TextButton.icon(
                      onPressed: () {
                        setState(() {
                          if (revealed) {
                            _revealedIds.remove(va.id);
                          } else {
                            _revealedIds.add(va.id);
                          }
                        });
                      },
                      icon: Icon(
                        revealed
                            ? Icons.visibility_off_outlined
                            : Icons.visibility_outlined,
                        size: 16,
                        color: fl.ink,
                      ),
                      label: Text(
                        revealed ? 'Hide' : 'Reveal',
                        style: TextStyle(
                          color: fl.ink,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ),
                    if (va.status == 'active')
                      TextButton.icon(
                        onPressed: () => _showMicroDeposits(va),
                        icon: Icon(
                          Icons.verified_outlined,
                          size: 16,
                          color: fl.moss,
                        ),
                        label: Text(
                          'Deposits',
                          style: TextStyle(
                            color: fl.moss,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ),
                  ],
                ),
              ],
            ],
          ),
        );
      },
    );
  }

  Future<void> _showMicroDeposits(VirtualAccountRow va) async {
    final state = context.read<AppState>();
    try {
      final items = await state.api.getVirtualAccountMicroDeposits(va.id);
      if (!mounted) return;
      showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: Text('${va.currencyIn} Micro-Deposits'),
          content: items.isEmpty
              ? const Text('No micro-deposits recorded yet.')
              : Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: items
                      .map((m) => Text(m.toString()))
                      .toList(),
                ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('Close'),
            ),
          ],
        ),
      );
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(e.toString())),
        );
      }
    }
  }

  Widget _buildWallets(AppState state) {
    final fl = context.fl;
    if (state.wallets.isEmpty) {
      return ListView(
        padding: const EdgeInsets.all(20),
        children: [
          FlCard(
            child: Text(
              'No wallets yet. Create a Due Vault wallet to receive settlements.',
              style: TextStyle(color: fl.muted),
            ),
          ),
        ],
      );
    }

    return ListView.separated(
      padding: const EdgeInsets.fromLTRB(20, 4, 20, 20),
      itemCount: state.wallets.length,
      separatorBuilder: (_, _) => const SizedBox(height: 12),
      itemBuilder: (context, index) {
        final w = state.wallets[index];
        final usd = state.walletUsdBalances[w.id] ?? 0;
        return FlCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Text(
                    w.kind == 'due_vault' ? 'Due Vault Wallet' : 'External Wallet',
                    style: TextStyle(
                      fontSize: 15,
                      fontWeight: FontWeight.w700,
                      color: fl.ink,
                    ),
                  ),
                  const Spacer(),
                  if (w.isPrimary)
                    const StatusBadge(status: 'active', label: 'Primary'),
                ],
              ),
              const SizedBox(height: 6),
              Text(
                '\$${usd.toStringAsFixed(2)} USD • ${w.networkFamily.toUpperCase()}',
                style: TextStyle(
                  fontSize: 18,
                  fontWeight: FontWeight.w800,
                  color: fl.ink,
                  fontFeatures: const [FontFeature.tabularFigures()],
                ),
              ),
              const SizedBox(height: 6),
              CopyFieldRow(label: 'Address', value: w.address),
            ],
          ),
        );
      },
    );
  }

  Widget _buildRecipients(AppState state) {
    final fl = context.fl;
    if (state.recipients.isEmpty) {
      return ListView(
        padding: const EdgeInsets.all(20),
        children: [
          FlCard(
            child: Text(
              'No saved recipients yet. Add a beneficiary to send global payouts.',
              style: TextStyle(color: fl.muted),
            ),
          ),
        ],
      );
    }

    return ListView.separated(
      padding: const EdgeInsets.fromLTRB(20, 4, 20, 20),
      itemCount: state.recipients.length,
      separatorBuilder: (_, _) => const SizedBox(height: 12),
      itemBuilder: (context, index) {
        final r = state.recipients[index];
        final rail = BankRailRegistry.bySchema(r.schema);
        return FlCard(
          child: Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      r.label,
                      style: TextStyle(
                        fontSize: 15,
                        fontWeight: FontWeight.w700,
                        color: fl.ink,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      '${rail.title} · ${r.schema}',
                      style: TextStyle(fontSize: 12, color: fl.muted),
                    ),
                  ],
                ),
              ),
              IconButton(
                tooltip: 'Remove recipient',
                onPressed: () async {
                  try {
                    await state.api.deleteRecipient(r.id);
                    await state.refreshDashboard(sync: true);
                  } catch (e) {
                    if (context.mounted) {
                      ScaffoldMessenger.of(context).showSnackBar(
                        SnackBar(content: Text(e.toString())),
                      );
                    }
                  }
                },
                icon: Icon(Icons.delete_outline, color: fl.danger, size: 20),
              ),
            ],
          ),
        );
      },
    );
  }
}
