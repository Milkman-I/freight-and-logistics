import 'package:fandl_mobile/data/models/money_models.dart';
import 'package:fandl_mobile/ui/core/theme/fl_colors.dart';
import 'package:fandl_mobile/ui/core/theme/fl_theme.dart';
import 'package:fandl_mobile/ui/core/widgets/fl_flag_avatar.dart';
import 'package:fandl_mobile/ui/core/widgets/fl_widgets.dart';
import 'package:fandl_mobile/ui/features/dashboard/view_models/dashboard_view_model.dart';
import 'package:flutter/services.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';

class DashboardView extends StatefulWidget {
  const DashboardView({super.key, required this.viewModel});

  final DashboardViewModel viewModel;

  @override
  State<DashboardView> createState() => _DashboardViewState();
}

class _DashboardViewState extends State<DashboardView> {
  final _usdFmt = NumberFormat.currency(symbol: r'$', decimalDigits: 2);
  bool _hideBalance = false;

  @override
  void initState() {
    super.initState();
    Future.microtask(() => widget.viewModel.load());
  }

  void _copy(String label, String value) {
    HapticFeedback.lightImpact();
    Clipboard.setData(ClipboardData(text: value));
    ScaffoldMessenger.of(context)
        .showSnackBar(SnackBar(content: Text('$label copied to clipboard')));
  }

  void _showVirtualAccountSheet(VirtualAccountModel va) {
    final c = FlColors.of(context);
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      builder: (ctx) {
        return Padding(
          padding: const EdgeInsets.fromLTRB(20, 8, 20, 28),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Row(
                children: [
                  FlFlagAvatar(code: va.currencyIn, size: 36),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          '${va.currencyIn} · ${va.schemaIn.toUpperCase()}',
                          style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800, color: c.ink),
                        ),
                        Text(
                          'Auto-settles to ${va.currencyOut} (${va.railOut})',
                          style: TextStyle(fontSize: 12, color: c.muted),
                        ),
                      ],
                    ),
                  ),
                  FlStatusPill.fromStatus(va.status),
                ],
              ),
              const SizedBox(height: 18),
              if (va.beneficiaryName != null && va.beneficiaryName!.isNotEmpty)
                _CopyDetailTile(
                  label: 'Beneficiary',
                  value: va.beneficiaryName!,
                  onCopy: () => _copy('Beneficiary', va.beneficiaryName!),
                ),
              if (va.iban != null && va.iban!.isNotEmpty)
                _CopyDetailTile(
                  label: 'IBAN',
                  value: va.iban!,
                  onCopy: () => _copy('IBAN', va.iban!),
                ),
              if (va.routingNumber != null && va.routingNumber!.isNotEmpty)
                _CopyDetailTile(
                  label: 'Routing number',
                  value: va.routingNumber!,
                  onCopy: () => _copy('Routing number', va.routingNumber!),
                ),
              if (va.accountNumber != null && va.accountNumber!.isNotEmpty)
                _CopyDetailTile(
                  label: 'Account number',
                  value: va.accountNumber!,
                  onCopy: () => _copy('Account number', va.accountNumber!),
                ),
              if (va.bankName != null && va.bankName!.isNotEmpty)
                _CopyDetailTile(
                  label: 'Bank',
                  value: va.bankName!,
                  onCopy: () => _copy('Bank name', va.bankName!),
                ),
              const SizedBox(height: 8),
              OutlinedButton.icon(
                onPressed: () {
                  final lines = <String>[
                    '${va.currencyIn} · ${va.schemaIn.toUpperCase()}',
                    if (va.beneficiaryName?.isNotEmpty == true)
                      'Beneficiary: ${va.beneficiaryName}',
                    if (va.iban?.isNotEmpty == true) 'IBAN: ${va.iban}',
                    if (va.routingNumber?.isNotEmpty == true) 'Routing: ${va.routingNumber}',
                    if (va.accountNumber?.isNotEmpty == true) 'Account: ${va.accountNumber}',
                    if (va.bankName?.isNotEmpty == true) 'Bank: ${va.bankName}',
                  ];
                  Navigator.pop(ctx);
                  _copy('All bank details', lines.join('\n'));
                },
                icon: const Icon(Icons.copy_all_rounded, size: 18),
                label: const Text('Copy all details'),
              ),
            ],
          ),
        );
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    final c = FlColors.of(context);

    return Scaffold(
      appBar: AppBar(
        title: const Text('Overview'),
        actions: [
          ListenableBuilder(
            listenable: widget.viewModel,
            builder: (context, _) {
              if (widget.viewModel.isLoading) {
                return const Padding(
                  padding: EdgeInsets.only(right: 16),
                  child: SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  ),
                );
              }
              return IconButton(
                onPressed: () {
                  HapticFeedback.lightImpact();
                  widget.viewModel.load(sync: true);
                },
                tooltip: 'Sync with Due',
                icon: const Icon(Icons.sync_rounded),
              );
            },
          ),
        ],
      ),
      body: ListenableBuilder(
        listenable: widget.viewModel,
        builder: (context, _) {
          final vm = widget.viewModel;
          final onboarding = vm.onboarding;
          final hasAccount = onboarding?.hasAccount == true;

          return RefreshIndicator(
            onRefresh: () => vm.load(sync: true),
            child: ListView(
              padding: const EdgeInsets.fromLTRB(16, 8, 16, 32),
              children: [
                if (vm.error != null) ...[
                  FlNoticeBanner(message: vm.error!),
                  const SizedBox(height: 14),
                ],

                // Deep-forest Balance Hero Card with atmospheric Moonrise backdrop
                Container(
                  padding: const EdgeInsets.all(22),
                  decoration: BoxDecoration(
                    color: const Color(0xFF163300),
                    borderRadius: BorderRadius.circular(28),
                    border: Border.all(color: const Color(0xFF2E5412)),
                    boxShadow: const [
                      BoxShadow(color: Color(0x28163300), blurRadius: 20, offset: Offset(0, 8)),
                    ],
                    image: const DecorationImage(
                      image: AssetImage('assets/images/emerald_moonrise.png'),
                      fit: BoxFit.cover,
                      opacity: 0.25,
                    ),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Row(
                            children: [
                              const Text(
                                'TOTAL TREASURY BALANCE',
                                style: TextStyle(
                                  fontSize: 11,
                                  fontWeight: FontWeight.w800,
                                  letterSpacing: 1.2,
                                  color: Color(0xFFA9BCA0),
                                ),
                              ),
                              const SizedBox(width: 6),
                              GestureDetector(
                                onTap: () {
                                  HapticFeedback.selectionClick();
                                  setState(() => _hideBalance = !_hideBalance);
                                },
                                child: Icon(
                                  _hideBalance
                                      ? Icons.visibility_off_outlined
                                      : Icons.visibility_outlined,
                                  size: 16,
                                  color: const Color(0xFFC9E3AE),
                                ),
                              ),
                            ],
                          ),
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                            decoration: BoxDecoration(
                              color: const Color(0xFF2A4012),
                              borderRadius: BorderRadius.circular(999),
                            ),
                            child: const Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                CircleAvatar(radius: 3, backgroundColor: Color(0xFF9FE870)),
                                SizedBox(width: 6),
                                Text(
                                  'Base · Live',
                                  style: TextStyle(
                                    fontSize: 11,
                                    fontWeight: FontWeight.w700,
                                    color: Color(0xFF9FE870),
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 10),
                      AnimatedSwitcher(
                        duration: const Duration(milliseconds: 200),
                        child: Text(
                          _hideBalance ? r'$ ••••••' : _usdFmt.format(vm.totalUsdBalance),
                          key: ValueKey<bool>(_hideBalance),
                          style: FlTheme.mono(
                            fontSize: 34,
                            fontWeight: FontWeight.w800,
                            color: const Color(0xFFF4FAEB),
                          ),
                        ),
                      ),
                      const SizedBox(height: 18),
                      Row(
                        children: [
                          _HeroActionPill(
                            icon: hasAccount
                                ? Icons.north_east_rounded
                                : Icons.verified_user_outlined,
                            label: hasAccount ? 'Send' : 'Setup',
                            primary: true,
                            onTap: () {
                              HapticFeedback.lightImpact();
                              context.go(hasAccount ? '/send' : '/kyc');
                            },
                          ),
                          const SizedBox(width: 8),
                          _HeroActionPill(
                            icon: Icons.south_west_rounded,
                            label: 'Receive',
                            onTap: () {
                              HapticFeedback.lightImpact();
                              if (vm.virtualAccounts.isNotEmpty) {
                                _showVirtualAccountSheet(vm.virtualAccounts.first);
                              } else {
                                context.go('/kyc');
                              }
                            },
                          ),
                          const SizedBox(width: 8),
                          _HeroActionPill(
                            icon: Icons.account_balance_outlined,
                            label: 'Accounts',
                            onTap: () {
                              HapticFeedback.lightImpact();
                              context.go('/kyc');
                            },
                          ),
                          const SizedBox(width: 8),
                          _HeroActionPill(
                            icon: Icons.sync_rounded,
                            label: 'Sync',
                            onTap: () {
                              HapticFeedback.lightImpact();
                              vm.load(sync: true);
                            },
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 16),

                if (vm.isLoading && onboarding == null) ...[
                  const FlShimmerBox(height: 76),
                  const SizedBox(height: 14),
                  const FlShimmerBox(height: 132),
                  const SizedBox(height: 14),
                  const FlShimmerBox(height: 160),
                ] else ...[
                  // Onboarding / KYC strip when not yet approved
                  if (onboarding == null || onboarding.kycStatus != 'approved') ...[
                    FlCard(
                      color: c.spring,
                      borderColor: c.moss.withValues(alpha: 0.3),
                      child: Row(
                        children: [
                          Container(
                            width: 40,
                            height: 40,
                            decoration: BoxDecoration(
                              color: c.ink,
                              borderRadius: BorderRadius.circular(12),
                            ),
                            child: Icon(Icons.verified_user_outlined, color: c.lime, size: 20),
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  hasAccount
                                      ? 'Verification status: ${onboarding!.kycStatus}'
                                      : 'Complete account onboarding',
                                  style: TextStyle(
                                    fontSize: 14,
                                    fontWeight: FontWeight.w800,
                                    color: c.ink,
                                  ),
                                ),
                                const SizedBox(height: 2),
                                Text(
                                  hasAccount
                                      ? 'Accept Terms & finish KYC/KYB to unlock USD & EUR accounts.'
                                      : 'Create your Due profile to issue US & European bank rails.',
                                  style: TextStyle(fontSize: 12, color: c.muted),
                                ),
                              ],
                            ),
                          ),
                          TextButton(
                            onPressed: () => context.go('/kyc'),
                            child: const Text('Open'),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 18),
                  ],

                  // Virtual Accounts
                  FlSectionHeader(
                    title: 'Virtual Accounts',
                    trailing: TextButton(
                      onPressed: () => context.go('/kyc'),
                      child: const Text('Manage'),
                    ),
                  ),
                  const SizedBox(height: 8),
                  if (vm.virtualAccounts.isEmpty)
                    FlEmptyState(
                      icon: Icons.account_balance_outlined,
                      illustration: 'wallet',
                      title: 'No virtual accounts yet',
                      subtitle: 'Open named USD Checking (ACH/Wire) or EUR SEPA IBAN details.',
                      action: OutlinedButton(
                        onPressed: () => context.go('/kyc'),
                        child: const Text('Open account'),
                      ),
                    )
                  else
                    SizedBox(
                      height: 148,
                      child: ListView.separated(
                        scrollDirection: Axis.horizontal,
                        itemCount: vm.virtualAccounts.length,
                        separatorBuilder: (_, _) => const SizedBox(width: 12),
                        itemBuilder: (context, idx) {
                          final va = vm.virtualAccounts[idx];
                          return SizedBox(
                            width: 266,
                            child: FlCard(
                              onTap: () => _showVirtualAccountSheet(va),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                children: [
                                  Row(
                                    children: [
                                      FlFlagAvatar(code: va.currencyIn, size: 28),
                                      const SizedBox(width: 8),
                                      Expanded(
                                        child: Text(
                                          '${va.currencyIn} · ${va.schemaIn.toUpperCase()}',
                                          style: TextStyle(
                                            fontSize: 13,
                                            fontWeight: FontWeight.w800,
                                            color: c.ink,
                                          ),
                                        ),
                                      ),
                                      FlStatusPill.fromStatus(va.status),
                                    ],
                                  ),
                                  Row(
                                    children: [
                                      Expanded(
                                        child: Text(
                                          va.displayIdentifier,
                                          maxLines: 1,
                                          overflow: TextOverflow.ellipsis,
                                          style: FlTheme.mono(fontSize: 13, color: c.ink),
                                        ),
                                      ),
                                      IconButton(
                                        onPressed: () => _copy('Account', va.displayIdentifier),
                                        icon: Icon(Icons.copy_rounded, size: 16, color: c.muted),
                                        visualDensity: VisualDensity.compact,
                                      ),
                                    ],
                                  ),
                                  Text(
                                    'Tap for bank details · ${va.currencyOut} (${va.railOut})',
                                    style: TextStyle(fontSize: 11, color: c.muted),
                                  ),
                                ],
                              ),
                            ),
                          );
                        },
                      ),
                    ),
                  const SizedBox(height: 20),

                  // Recent Transfers
                  FlSectionHeader(
                    title: 'Recent Activity',
                    trailing: TextButton(
                      onPressed: () => context.go('/activity'),
                      child: const Text('View all'),
                    ),
                  ),
                  const SizedBox(height: 8),
                  if (vm.transfers.isEmpty)
                    const FlEmptyState(
                      icon: Icons.receipt_long_outlined,
                      illustration: 'empty_activity',
                      title: 'No transfers yet',
                      subtitle: 'Inbound collections and global payouts will appear here.',
                    )
                  else
                    FlCard(
                      padding: EdgeInsets.zero,
                      child: Column(
                        children: [
                          for (var i = 0; i < vm.transfers.take(5).length; i++) ...[
                            if (i > 0) const Divider(),
                            ListTile(
                              onTap: () => context.go('/activity'),
                              leading: CircleAvatar(
                                backgroundColor: vm.transfers[i].isIncoming ? c.spring : c.fog,
                                child: Icon(
                                  vm.transfers[i].isIncoming
                                      ? Icons.south_west_rounded
                                      : Icons.north_east_rounded,
                                  size: 18,
                                  color: c.ink,
                                ),
                              ),
                              title: Text(
                                vm.transfers[i].counterparty.isNotEmpty
                                    ? vm.transfers[i].counterparty
                                    : vm.transfers[i].description,
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: TextStyle(
                                  fontSize: 14,
                                  fontWeight: FontWeight.w700,
                                  color: c.ink,
                                ),
                              ),
                              subtitle: Padding(
                                padding: const EdgeInsets.only(top: 4),
                                child: Row(
                                  children: [
                                    FlStatusPill.fromStatus(vm.transfers[i].status),
                                    if (vm.transfers[i].rail != null) ...[
                                      const SizedBox(width: 6),
                                      Text(
                                        vm.transfers[i].rail!,
                                        style: TextStyle(fontSize: 11, color: c.muted),
                                      ),
                                    ],
                                  ],
                                ),
                              ),
                              trailing: Text(
                                '${vm.transfers[i].isIncoming ? '+' : '-'}${vm.transfers[i].amountMajor.toStringAsFixed(2)} ${vm.transfers[i].currency}',
                                style: FlTheme.mono(
                                  fontSize: 13,
                                  fontWeight: FontWeight.w700,
                                  color: vm.transfers[i].isIncoming ? c.moss : c.ink,
                                ),
                              ),
                            ),
                          ],
                        ],
                      ),
                    ),
                ],
              ],
            ),
          );
        },
      ),
    );
  }
}

class _HeroActionPill extends StatelessWidget {
  const _HeroActionPill({
    required this.icon,
    required this.label,
    required this.onTap,
    this.primary = false,
  });

  final IconData icon;
  final String label;
  final VoidCallback onTap;
  final bool primary;

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Material(
        color: primary ? const Color(0xFF9FE870) : const Color(0xFF23470B),
        borderRadius: BorderRadius.circular(18),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: onTap,
          child: Container(
            padding: const EdgeInsets.symmetric(vertical: 10),
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(18),
              border: primary ? null : Border.all(color: const Color(0xFF33461F)),
            ),
            child: Column(
              children: [
                Icon(
                  icon,
                  size: 18,
                  color: primary ? const Color(0xFF163300) : const Color(0xFFE9F5DF),
                ),
                const SizedBox(height: 4),
                Text(
                  label,
                  style: TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.w800,
                    color: primary ? const Color(0xFF163300) : const Color(0xFFE9F5DF),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _CopyDetailTile extends StatelessWidget {
  const _CopyDetailTile({required this.label, required this.value, required this.onCopy});

  final String label;
  final String value;
  final VoidCallback onCopy;

  @override
  Widget build(BuildContext context) {
    final c = FlColors.of(context);
    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
      decoration: BoxDecoration(
        color: c.fog,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: c.line),
      ),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(label, style: TextStyle(fontSize: 11, color: c.muted)),
                const SizedBox(height: 2),
                Text(value, style: FlTheme.mono(fontSize: 13, color: c.ink)),
              ],
            ),
          ),
          IconButton(
            onPressed: onCopy,
            icon: Icon(Icons.copy_rounded, size: 17, color: c.moss),
          ),
        ],
      ),
    );
  }
}
