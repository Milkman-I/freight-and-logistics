import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../../../banks/bank_rail.dart';
import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/fl_widgets.dart';
import '../../../data/models/money_models.dart';
import '../../state/app_state.dart';

class HomeScreen extends StatelessWidget {
  const HomeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();
    final fl = context.fl;
    final moneyFmt = NumberFormat.currency(symbol: '\$', decimalDigits: 2);
    final kycStatus = state.onboarding?.kycStatus ?? 'not_started';
    final recent = state.transfers.take(3).toList();

    return Scaffold(
      body: SafeArea(
        child: RefreshIndicator(
          color: fl.ink,
          backgroundColor: fl.lime,
          onRefresh: () => state.bootstrap(sync: true),
          child: ListView(
            padding: const EdgeInsets.fromLTRB(20, 12, 20, 28),
            children: [
              // Header
              Row(
                children: [
                  const FlLogo(size: 22),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      state.userName,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                        fontSize: 16,
                        fontWeight: FontWeight.w700,
                        color: fl.ink,
                      ),
                    ),
                  ),
                  StatusBadge(
                    status: kycStatus == 'approved' ? 'approved' : kycStatus,
                    label: kycStatus == 'approved'
                        ? 'Verified'
                        : state.onboarding?.openTasksCount != 0
                            ? 'Action Needed'
                            : null,
                  ),
                  const SizedBox(width: 6),
                  IconButton(
                    tooltip: 'Profile',
                    onPressed: () => context.go('/profile'),
                    icon: CircleAvatar(
                      radius: 16,
                      backgroundColor: fl.spring,
                      child: Icon(Icons.person_outline, size: 18, color: fl.ink),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 18),

              // Hero Balance Card
              FlCard(
                padding: const EdgeInsets.all(20),
                backgroundColor: fl.fog,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Text(
                          'Total Balance',
                          style: TextStyle(
                            fontSize: 13,
                            fontWeight: FontWeight.w600,
                            color: fl.muted,
                          ),
                        ),
                        const Spacer(),
                        Container(
                          padding: const EdgeInsets.symmetric(
                            horizontal: 10,
                            vertical: 4,
                          ),
                          decoration: BoxDecoration(
                            color: fl.paper,
                            borderRadius: BorderRadius.circular(999),
                            border: Border.all(color: fl.line),
                          ),
                          child: Text(
                            state.primaryWallet != null
                                ? 'USDT • ${state.primaryWallet!.networkFamily.toUpperCase()}'
                                : 'No Wallet',
                            style: TextStyle(
                              fontSize: 11,
                              fontWeight: FontWeight.w700,
                              color: fl.ink,
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 10),
                    Row(
                      children: [
                        Text(
                          state.hideBalances
                              ? '••••••'
                              : moneyFmt.format(state.totalUsdBalance),
                          style: TextStyle(
                            fontSize: 34,
                            fontWeight: FontWeight.w800,
                            letterSpacing: -1,
                            color: fl.ink,
                            fontFeatures: const [FontFeature.tabularFigures()],
                          ),
                        ),
                        const SizedBox(width: 8),
                        IconButton(
                          onPressed: state.toggleHideBalances,
                          icon: Icon(
                            state.hideBalances
                                ? Icons.visibility_outlined
                                : Icons.visibility_off_outlined,
                            size: 20,
                            color: fl.muted,
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 16),
                    Row(
                      children: [
                        Expanded(
                          child: FlPillButton(
                            label: 'Send',
                            icon: Icons.arrow_upward_rounded,
                            onPressed: () => context.push('/send'),
                          ),
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: FlPillButton(
                            label: 'Receive',
                            icon: Icons.arrow_downward_rounded,
                            primary: false,
                            onPressed: () => context.go('/accounts'),
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 24),

              // Virtual Bank Accounts Carousel
              Row(
                children: [
                  Text(
                    'Virtual Bank Accounts',
                    style: TextStyle(
                      fontSize: 16,
                      fontWeight: FontWeight.w700,
                      color: fl.ink,
                    ),
                  ),
                  const Spacer(),
                  TextButton(
                    onPressed: () => context.go('/accounts'),
                    child: Text(
                      'See all',
                      style: TextStyle(
                        color: fl.moss,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 8),
              if (state.virtualAccounts.isEmpty)
                FlCard(
                  onTap: () => context.go('/accounts'),
                  child: Row(
                    children: [
                      Icon(Icons.account_balance_outlined, color: fl.moss),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Text(
                          'Open a USD, EUR, or GBP virtual bank account to receive wires.',
                          style: TextStyle(fontSize: 13, color: fl.muted),
                        ),
                      ),
                      Icon(Icons.chevron_right, color: fl.muted),
                    ],
                  ),
                )
              else
                SizedBox(
                  height: 136,
                  child: ListView.separated(
                    scrollDirection: Axis.horizontal,
                    itemCount: state.virtualAccounts.length,
                    separatorBuilder: (_, _) => const SizedBox(width: 12),
                    itemBuilder: (context, index) {
                      final va = state.virtualAccounts[index];
                      final rail = BankRailRegistry.bySchema(va.schemaIn);
                      final fields = rail.extractDepositFields(va);
                      final primaryField = fields.isNotEmpty ? fields.last : null;

                      return SizedBox(
                        width: 230,
                        child: FlCard(
                          onTap: () => context.go('/accounts'),
                          padding: const EdgeInsets.all(14),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                children: [
                                  Text(
                                    va.currencyIn,
                                    style: TextStyle(
                                      fontSize: 16,
                                      fontWeight: FontWeight.w800,
                                      color: fl.ink,
                                    ),
                                  ),
                                  const Spacer(),
                                  StatusBadge(status: va.status),
                                ],
                              ),
                              const SizedBox(height: 4),
                              Text(
                                rail.railLabel,
                                style: TextStyle(fontSize: 12, color: fl.muted),
                              ),
                              const Spacer(),
                              if (primaryField != null)
                                Text(
                                  '${primaryField.label}: ${_maskTail(primaryField.value)}',
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: TextStyle(
                                    fontSize: 13,
                                    fontWeight: FontWeight.w600,
                                    color: fl.ink,
                                    fontFeatures: const [
                                      FontFeature.tabularFigures(),
                                    ],
                                  ),
                                ),
                            ],
                          ),
                        ),
                      );
                    },
                  ),
                ),
              const SizedBox(height: 24),

              // Recent Activity
              Row(
                children: [
                  Text(
                    'Recent Activity',
                    style: TextStyle(
                      fontSize: 16,
                      fontWeight: FontWeight.w700,
                      color: fl.ink,
                    ),
                  ),
                  const Spacer(),
                  TextButton(
                    onPressed: () => context.go('/activity'),
                    child: Text(
                      'View all',
                      style: TextStyle(
                        color: fl.moss,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 8),
              if (recent.isEmpty)
                FlCard(
                  child: Text(
                    'No transfers yet. Send funds or share your virtual account details to get started.',
                    style: TextStyle(fontSize: 13, color: fl.muted),
                  ),
                )
              else
                FlCard(
                  padding: const EdgeInsets.symmetric(vertical: 6),
                  child: Column(
                    children: [
                      for (var i = 0; i < recent.length; i++) ...[
                        _TransferTile(transfer: recent[i]),
                        if (i < recent.length - 1) const Divider(),
                      ],
                    ],
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }

  String _maskTail(String v) {
    if (v.length <= 4) return v;
    return '•••• ${v.substring(v.length - 4)}';
  }
}

class _TransferTile extends StatelessWidget {
  const _TransferTile({required this.transfer});

  final TransferRow transfer;

  @override
  Widget build(BuildContext context) {
    final fl = context.fl;
    final isInbound = transfer.direction == 'in';
    final sign = isInbound ? '+' : '-';
    final amountStr = '$sign${transfer.amount.toStringAsFixed(2)} ${transfer.currency}';

    return ListTile(
      onTap: () => context.go('/activity'),
      leading: CircleAvatar(
        backgroundColor: isInbound ? fl.spring : fl.paper,
        child: Icon(
          isInbound ? Icons.south_west_rounded : Icons.north_east_rounded,
          color: isInbound ? fl.success : fl.ink,
          size: 18,
        ),
      ),
      title: Text(
        transfer.counterparty.isNotEmpty
            ? transfer.counterparty
            : transfer.description,
        maxLines: 1,
        overflow: TextOverflow.ellipsis,
        style: TextStyle(
          fontWeight: FontWeight.w600,
          fontSize: 14,
          color: fl.ink,
        ),
      ),
      subtitle: Text(
        transfer.rail ?? transfer.category,
        style: TextStyle(fontSize: 12, color: fl.muted),
      ),
      trailing: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        crossAxisAlignment: CrossAxisAlignment.end,
        children: [
          Text(
            amountStr,
            style: TextStyle(
              fontWeight: FontWeight.w700,
              fontSize: 14,
              color: isInbound ? fl.success : fl.ink,
              fontFeatures: const [FontFeature.tabularFigures()],
            ),
          ),
          const SizedBox(height: 2),
          StatusBadge(status: transfer.status),
        ],
      ),
    );
  }
}
