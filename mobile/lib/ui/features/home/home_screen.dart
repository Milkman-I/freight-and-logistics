import 'package:material_ui/material_ui.dart';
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
            padding: const EdgeInsets.fromLTRB(20, 12, 20, 108),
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
                      child: Icon(
                        Icons.person_outline,
                        size: 18,
                        color: fl.ink,
                      ),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 18),

              // Hero Balance Card
              RepaintBoundary(
                child: FlSlideFadeIn(
                  duration: const Duration(milliseconds: 360),
                  offsetY: 16,
                  child: ClipRRect(
                    borderRadius: BorderRadius.circular(22),
                    child: Container(
                      decoration: BoxDecoration(
                        gradient: const LinearGradient(
                          begin: Alignment.topLeft,
                          end: Alignment.bottomRight,
                          colors: [Color(0xFF163300), Color(0xFF234B07)],
                        ),
                        boxShadow: [
                          BoxShadow(
                            color: const Color(0xFF163300)
                                .withValues(alpha: 0.14),
                            blurRadius: 14,
                            offset: const Offset(0, 6),
                          ),
                        ],
                      ),
                      child: Stack(
                        children: [
                          Positioned.fill(
                            child: Image.asset(
                              'assets/images/emerald_moonrise.png',
                              fit: BoxFit.cover,
                              alignment: Alignment.centerRight,
                              cacheWidth: 900,
                              filterQuality: FilterQuality.low,
                              opacity: const AlwaysStoppedAnimation(0.16),
                            ),
                          ),
                          Padding(
                            padding: const EdgeInsets.all(22),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Row(
                                  children: [
                                    const Text(
                                      'Total Balance',
                                      style: TextStyle(
                                        fontSize: 13,
                                        fontWeight: FontWeight.w500,
                                        color: Color(0xFFB7D49E),
                                      ),
                                    ),
                                    const Spacer(),
                                    Container(
                                      padding: const EdgeInsets.symmetric(
                                        horizontal: 10,
                                        vertical: 4,
                                      ),
                                      decoration: BoxDecoration(
                                        color: Colors.white.withValues(
                                          alpha: 0.12,
                                        ),
                                        borderRadius: BorderRadius.circular(
                                          999,
                                        ),
                                      ),
                                      child: Text(
                                        state.primaryWallet != null
                                            ? '${state.settlementCurrency} • ${state.primaryWallet!.networkFamily.toUpperCase()}'
                                            : 'No Wallet',
                                        style: const TextStyle(
                                          fontSize: 11,
                                          fontWeight: FontWeight.w700,
                                          color: Color(0xFFE9F5DF),
                                        ),
                                      ),
                                    ),
                                  ],
                                ),
                                const SizedBox(height: 10),
                                Row(
                                  crossAxisAlignment: CrossAxisAlignment.center,
                                  children: [
                                    Expanded(
                                      child: Text(
                                        state.hideBalances
                                            ? '••••••'
                                            : moneyFmt.format(
                                                state.totalUsdBalance,
                                              ),
                                        style: const TextStyle(
                                          fontSize: 36,
                                          fontWeight: FontWeight.w800,
                                          letterSpacing: -1.2,
                                          color: Colors.white,
                                          fontFeatures: [
                                            FontFeature.tabularFigures(),
                                          ],
                                        ),
                                      ),
                                    ),
                                    IconButton(
                                      tooltip: state.hideBalances
                                          ? 'Show balance'
                                          : 'Hide balance',
                                      onPressed: state.toggleHideBalances,
                                      icon: Icon(
                                        state.hideBalances
                                            ? Icons.visibility_outlined
                                            : Icons.visibility_off_outlined,
                                        size: 20,
                                        color: const Color(0xFFB7D49E),
                                      ),
                                    ),
                                  ],
                                ),
                                const SizedBox(height: 18),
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
                                      child: OutlinedButton.icon(
                                        onPressed: () =>
                                            context.go('/accounts'),
                                        style: OutlinedButton.styleFrom(
                                          foregroundColor: Colors.white,
                                          side: BorderSide(
                                            color: Colors.white.withValues(
                                              alpha: 0.25,
                                            ),
                                          ),
                                          padding: const EdgeInsets.symmetric(
                                            horizontal: 20,
                                            vertical: 14,
                                          ),
                                          shape: const StadiumBorder(),
                                        ),
                                        icon: const Icon(
                                          Icons.arrow_downward_rounded,
                                          size: 18,
                                        ),
                                        label: const Text(
                                          'Receive',
                                          style: TextStyle(
                                            fontWeight: FontWeight.w700,
                                            fontSize: 14,
                                          ),
                                        ),
                                      ),
                                    ),
                                  ],
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
              if (state.error != null) ...[
                const SizedBox(height: 14),
                FlCard(
                  backgroundColor: fl.danger.withValues(alpha: 0.1),
                  padding: const EdgeInsets.symmetric(
                    horizontal: 14,
                    vertical: 12,
                  ),
                  child: Row(
                    children: [
                      Icon(
                        Icons.error_outline_rounded,
                        color: fl.danger,
                        size: 20,
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Text(
                          state.error!,
                          style: TextStyle(
                            fontSize: 12.5,
                            fontWeight: FontWeight.w500,
                            color: fl.danger,
                          ),
                        ),
                      ),
                      TextButton(
                        onPressed: () => state.refreshDashboard(sync: true),
                        child: Text(
                          'Retry',
                          style: TextStyle(
                            color: fl.danger,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ],
              if (kycStatus != 'approved' ||
                  (state.onboarding?.openTasksCount ?? 0) > 0) ...[
                const SizedBox(height: 14),
                FlCard(
                  onTap: () => context.go('/profile'),
                  backgroundColor: fl.warning.withValues(alpha: 0.1),
                  padding: const EdgeInsets.symmetric(
                    horizontal: 14,
                    vertical: 12,
                  ),
                  child: Row(
                    children: [
                      Icon(
                        Icons.verified_user_outlined,
                        color: fl.warning,
                        size: 20,
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Text(
                          (state.onboarding?.openTasksCount ?? 0) > 0
                              ? '${state.onboarding!.openTasksCount} verification task(s) need attention.'
                              : 'Complete verification to unlock all bank rails.',
                          style: TextStyle(
                            fontSize: 13,
                            fontWeight: FontWeight.w600,
                            color: fl.ink,
                          ),
                        ),
                      ),
                      Icon(Icons.chevron_right_rounded, color: fl.muted),
                    ],
                  ),
                ),
              ],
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
                EmptyStateCard(
                  icon: Icons.account_balance_outlined,
                  svgAsset: 'assets/svg/plain_credit_card.svg',
                  title: 'No virtual accounts yet',
                  subtitle: 'Open a USD, EUR, or GBP account to receive bank transfers.',
                  actionLabel: 'Open Account',
                  onAction: () => context.go('/accounts'),
                )
              else
                SizedBox(
                  height: 146,
                  child: ListView.separated(
                    scrollDirection: Axis.horizontal,
                    itemCount: state.virtualAccounts.length,
                    separatorBuilder: (_, _) => const SizedBox(width: 12),
                    itemBuilder: (context, index) {
                      final va = state.virtualAccounts[index];
                      final rail = BankRailRegistry.bySchema(va.schemaIn);
                      final fields = rail.extractDepositFields(va);
                      final primaryField = fields.isNotEmpty
                          ? fields.last
                          : null;

                      return SizedBox(
                        width: 240,
                        child: FlCard(
                          onTap: () => context.go('/accounts'),
                          padding: const EdgeInsets.all(14),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                children: [
                                  CurrencyBadge(code: va.currencyIn, size: 32),
                                  const SizedBox(width: 8),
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
                              const SizedBox(height: 8),
                              Row(
                                children: [
                                  RailIconSvg(
                                    railOrSchema: va.schemaIn,
                                    size: 18,
                                  ),
                                  const SizedBox(width: 6),
                                  Expanded(
                                    child: Text(
                                      rail.railLabel,
                                      maxLines: 1,
                                      overflow: TextOverflow.ellipsis,
                                      style: TextStyle(
                                        fontSize: 12,
                                        color: fl.muted,
                                      ),
                                    ),
                                  ),
                                ],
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
                const EmptyStateCard(
                  icon: Icons.receipt_long_outlined,
                  svgAsset: 'assets/svg/transfer_money.svg',
                  title: 'No transfers yet',
                  subtitle: 'Send funds or share your virtual account details to get started.',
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
    final amountStr =
        '$sign${transfer.amount.toStringAsFixed(2)} ${transfer.currency}';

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
