import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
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
      appBar: AppBar(title: const Text('Accounts')),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 4, 20, 14),
            child: _AccountsPillSwitcher(
              selected: _tab,
              onChanged: (tab) => setState(() => _tab = tab),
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
        minimum: const EdgeInsets.fromLTRB(20, 8, 20, 92),
        child: Center(
          heightFactor: 1,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 420),
            child: switch (_tab) {
              _AccountsTab.virtualAccounts => FlPillButton(
                label: 'Open Virtual Account',
                icon: Icons.add_rounded,
                expand: true,
                onPressed: () => showModalBottomSheet<void>(
                  context: context,
                  useRootNavigator: true,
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
                      ScaffoldMessenger.of(context)
                          .showSnackBar(SnackBar(content: Text(e.toString())));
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
                  useRootNavigator: true,
                  isScrollControlled: true,
                  builder: (_) => const RecipientFormSheet(),
                ),
              ),
            },
          ),
        ),
      ),
    );
  }

  Widget _buildVirtualAccounts(AppState state) {
    final fl = context.fl;
    if (state.virtualAccounts.isEmpty) {
      return ListView(
        padding: const EdgeInsets.all(20),
        children: [
          EmptyStateCard(
            icon: Icons.account_balance_outlined,
            svgAsset: 'assets/svg/plain_credit_card.svg',
            title: 'No virtual accounts yet',
            subtitle: 'Tap "Open Virtual Account" below to create a USD, EUR, or GBP receiving account.',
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
                  CurrencyBadge(code: va.currencyIn, size: 38),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          '${va.currencyIn} · ${rail.shortTitle}',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(
                            fontSize: 16,
                            fontWeight: FontWeight.w800,
                            color: fl.ink,
                          ),
                        ),
                        Text(
                          'Settles to ${va.currencyOut} (${va.railOut.toUpperCase()})',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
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
                const SizedBox(height: 10),
                Row(
                  children: [
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: () {
                          HapticFeedback.selectionClick();
                          setState(() {
                            if (revealed) {
                              _revealedIds.remove(va.id);
                            } else {
                              _revealedIds.add(va.id);
                            }
                          });
                        },
                        style: OutlinedButton.styleFrom(
                          foregroundColor: fl.ink,
                          side: BorderSide(color: fl.line, width: 1.2),
                          shape: const StadiumBorder(),
                          padding: const EdgeInsets.symmetric(vertical: 11),
                        ),
                        icon: Icon(
                          revealed
                              ? Icons.visibility_off_outlined
                              : Icons.visibility_outlined,
                          size: 16,
                        ),
                        label: Text(
                          revealed ? 'Hide' : 'Reveal',
                          style: const TextStyle(
                            fontWeight: FontWeight.w700,
                            fontSize: 13,
                          ),
                        ),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: FilledButton.icon(
                        onPressed: () async {
                          final summary = fields
                              .map((f) => '${f.label}: ${f.value}')
                              .join('\n');
                          await Clipboard.setData(ClipboardData(text: summary));
                          await HapticFeedback.lightImpact();
                          if (context.mounted) {
                            ScaffoldMessenger.of(context).showSnackBar(
                              SnackBar(
                                content: Text(
                                  '${va.currencyIn} account details copied',
                                ),
                                duration: const Duration(seconds: 2),
                              ),
                            );
                          }
                        },
                        style: FilledButton.styleFrom(
                          backgroundColor: fl.lime,
                          foregroundColor: fl.onLime,
                          elevation: 0,
                          shape: const StadiumBorder(),
                          padding: const EdgeInsets.symmetric(vertical: 11),
                        ),
                        icon: const Icon(Icons.copy_rounded, size: 16),
                        label: const Text(
                          'Copy',
                          style: TextStyle(
                            fontWeight: FontWeight.w700,
                            fontSize: 13,
                          ),
                        ),
                      ),
                    ),
                    if (va.status == 'active') ...[
                      const SizedBox(width: 4),
                      IconButton(
                        tooltip: 'Micro-deposits',
                        onPressed: () => _showMicroDeposits(va),
                        icon: Icon(
                          Icons.verified_outlined,
                          size: 19,
                          color: fl.moss,
                        ),
                      ),
                    ],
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
      showGeneralDialog<void>(
        context: context,
        barrierDismissible: true,
        barrierLabel: 'Dismiss',
        barrierColor: Colors.black.withValues(alpha: 0.45),
        transitionDuration: const Duration(milliseconds: 220),
        pageBuilder: (ctx, _, _) {
          final fl = ctx.fl;
          return Center(
            child: Material(
              color: Colors.transparent,
              child: Container(
                width: 360,
                margin: const EdgeInsets.symmetric(horizontal: 24),
                padding: const EdgeInsets.fromLTRB(22, 22, 22, 18),
                decoration: BoxDecoration(
                  color: fl.paper,
                  borderRadius: BorderRadius.circular(24),
                  border: Border.all(color: fl.line),
                ),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Row(
                      children: [
                        CurrencyFlagSvg(currency: va.currencyIn, size: 28),
                        const SizedBox(width: 10),
                        Expanded(
                          child: Text(
                            '${va.currencyIn} Deposits',
                            style: TextStyle(
                              fontSize: 17,
                              fontWeight: FontWeight.w800,
                              color: fl.ink,
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 14),
                    if (items.isEmpty)
                      Padding(
                        padding: const EdgeInsets.symmetric(vertical: 16),
                        child: Text(
                          'No micro-deposits recorded yet.',
                          textAlign: TextAlign.center,
                          style: TextStyle(color: fl.muted, fontSize: 13.5),
                        ),
                      )
                    else
                      ConstrainedBox(
                        constraints: const BoxConstraints(maxHeight: 340),
                        child: SingleChildScrollView(
                          child: Column(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              for (final m in items) ...[
                                _DepositSummaryCard(
                                  deposit: m,
                                  fallbackCurrency: va.currencyIn,
                                ),
                                const SizedBox(height: 8),
                              ],
                            ],
                          ),
                        ),
                      ),
                    const SizedBox(height: 8),
                    FlPillButton(
                      label: 'Close',
                      primary: false,
                      height: 46,
                      expand: true,
                      onPressed: () => Navigator.pop(ctx),
                    ),
                  ],
                ),
              ),
            ),
          );
        },
        transitionBuilder: (ctx, anim, _, child) {
          final curved = CurvedAnimation(
            parent: anim,
            curve: Curves.easeOutCubic,
          );
          return FadeTransition(
            opacity: curved,
            child: ScaleTransition(
              scale: Tween<double>(begin: 0.92, end: 1.0).animate(curved),
              child: child,
            ),
          );
        },
      );
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(e.toString())));
      }
    }
  }

  Widget _buildWallets(AppState state) {
    final fl = context.fl;
    if (state.wallets.isEmpty) {
      return ListView(
        padding: const EdgeInsets.all(20),
        children: const [
          EmptyStateCard(
            icon: Icons.account_balance_wallet_outlined,
            svgAsset: 'assets/svg/wallet.svg',
            title: 'No wallets yet',
            subtitle: 'Create a Due Vault wallet below to hold balances and receive settlements.',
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
                    w.kind == 'due_vault'
                        ? 'Due Vault Wallet'
                        : 'External Wallet',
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
        children: const [
          EmptyStateCard(
            icon: Icons.person_add_alt_1_outlined,
            svgAsset: 'assets/svg/payments.svg',
            title: 'No saved recipients',
            subtitle:
                'Add a beneficiary below to send fast global bank transfers.',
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
              RailIconSvg(railOrSchema: r.schema, size: 36),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      r.label,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                        fontSize: 15,
                        fontWeight: FontWeight.w700,
                        color: fl.ink,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      '${rail.title} · ${r.schema}',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(fontSize: 12, color: fl.muted),
                    ),
                  ],
                ),
              ),
              IconButton(
                tooltip: 'Remove recipient',
                onPressed: () async {
                  final confirm = await showFlConfirmDialog(
                    context: context,
                    icon: Icons.delete_outline_rounded,
                    title: 'Remove recipient?',
                    message:
                        'Are you sure you want to remove ${r.label} from your saved recipients?',
                    confirmLabel: 'Remove',
                    destructive: true,
                  );
                  if (!confirm) return;
                  try {
                    await state.api.deleteRecipient(r.id);
                    await state.refreshDashboard(sync: true);
                  } catch (e) {
                    if (context.mounted) {
                      ScaffoldMessenger.of(context)
                          .showSnackBar(SnackBar(content: Text(e.toString())));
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

class _DepositSummaryCard extends StatelessWidget {
  const _DepositSummaryCard({
    required this.deposit,
    required this.fallbackCurrency,
  });

  final Map<String, dynamic> deposit;
  final String fallbackCurrency;

  @override
  Widget build(BuildContext context) {
    final fl = context.fl;
    final amountVal =
        double.tryParse(
          (deposit['amount'] ?? deposit['value'] ?? '0').toString(),
        ) ??
        0;
    final currency = (deposit['currency'] ?? fallbackCurrency).toString();
    final source = deposit['source'];
    final bankName = source is Map ? source['bankName']?.toString() : null;
    final rail = deposit['rail']?.toString().toUpperCase();
    final date = deposit['createdAt']?.toString().split('T').first;
    final subtitleParts = [
      if (bankName != null && bankName.isNotEmpty) bankName,
      if (rail != null && rail.isNotEmpty) rail,
      if (date != null && date.isNotEmpty) date,
    ];

    return FlCard(
      padding: const EdgeInsets.all(12),
      child: Row(
        children: [
          if (rail != null && rail.isNotEmpty) ...[
            RailIconSvg(railOrSchema: rail, size: 32),
            const SizedBox(width: 10),
          ],
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '${amountVal.toStringAsFixed(2)} $currency',
                  style: TextStyle(
                    fontWeight: FontWeight.w700,
                    fontSize: 14,
                    color: fl.ink,
                    fontFeatures: const [FontFeature.tabularFigures()],
                  ),
                ),
                if (subtitleParts.isNotEmpty) ...[
                  const SizedBox(height: 2),
                  Text(
                    subtitleParts.join(' • '),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(fontSize: 12, color: fl.muted),
                  ),
                ],
              ],
            ),
          ),
          if (deposit['status'] != null) ...[
            const SizedBox(width: 8),
            StatusBadge(status: deposit['status'].toString()),
          ],
        ],
      ),
    );
  }
}

class _AccountsPillSwitcher extends StatelessWidget {
  const _AccountsPillSwitcher({
    required this.selected,
    required this.onChanged,
  });

  final _AccountsTab selected;
  final ValueChanged<_AccountsTab> onChanged;

  @override
  Widget build(BuildContext context) {
    final fl = context.fl;
    final index = switch (selected) {
      _AccountsTab.virtualAccounts => 0,
      _AccountsTab.wallets => 1,
      _AccountsTab.recipients => 2,
    };
    final alignment = switch (index) {
      0 => Alignment.centerLeft,
      1 => Alignment.center,
      _ => Alignment.centerRight,
    };
    const labels = [
      (_AccountsTab.virtualAccounts, 'Virtual'),
      (_AccountsTab.wallets, 'Wallets'),
      (_AccountsTab.recipients, 'Recipients'),
    ];

    return Container(
      height: 46,
      padding: const EdgeInsets.all(4),
      decoration: BoxDecoration(
        color: fl.fog,
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: fl.line),
      ),
      child: Stack(
        children: [
          AnimatedAlign(
            alignment: alignment,
            duration: const Duration(milliseconds: 240),
            curve: Curves.easeOutCubic,
            child: FractionallySizedBox(
              widthFactor: 1 / 3,
              heightFactor: 1,
              child: Container(
                decoration: BoxDecoration(
                  color: fl.ink,
                  borderRadius: BorderRadius.circular(999),
                ),
              ),
            ),
          ),
          Row(
            children: [
              for (final item in labels)
                Expanded(
                  child: InkWell(
                    onTap: () {
                      HapticFeedback.selectionClick();
                      onChanged(item.$1);
                    },
                    borderRadius: BorderRadius.circular(999),
                    splashColor: Colors.transparent,
                    highlightColor: Colors.transparent,
                    child: Center(
                      child: AnimatedDefaultTextStyle(
                        duration: const Duration(milliseconds: 200),
                        style: TextStyle(
                          fontSize: 13,
                          fontWeight: selected == item.$1
                              ? FontWeight.w700
                              : FontWeight.w500,
                          color: selected == item.$1 ? fl.paper : fl.muted,
                        ),
                        child: Text(item.$2),
                      ),
                    ),
                  ),
                ),
            ],
          ),
        ],
      ),
    );
  }
}
