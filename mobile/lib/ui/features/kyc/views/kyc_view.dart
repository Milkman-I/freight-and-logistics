import 'package:fandl_mobile/ui/core/theme/fl_colors.dart';
import 'package:fandl_mobile/ui/core/theme/fl_theme.dart';
import 'package:fandl_mobile/ui/core/widgets/fl_flag_avatar.dart';
import 'package:fandl_mobile/ui/core/widgets/fl_illustration.dart';
import 'package:fandl_mobile/ui/core/widgets/fl_widgets.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../view_models/kyc_view_model.dart';

class KycView extends StatefulWidget {
  const KycView({
    super.key,
    required this.viewModel,
    required this.isDarkMode,
    required this.onToggleTheme,
  });

  final KycViewModel viewModel;
  final bool isDarkMode;
  final VoidCallback onToggleTheme;

  @override
  State<KycView> createState() => _KycViewState();
}

class _KycViewState extends State<KycView> {
  final _nameCtrl = TextEditingController();
  String _accountType = 'individual';
  String? _country;
  String? _category;

  @override
  void initState() {
    super.initState();
    Future.microtask(() => widget.viewModel.load(accountType: _accountType));
  }

  @override
  void dispose() {
    _nameCtrl.dispose();
    super.dispose();
  }

  Future<void> _launchExternal(String? url) async {
    if (url == null || url.isEmpty) return;
    final uri = Uri.tryParse(url);
    if (uri == null || !uri.isScheme('https')) return;
    await launchUrl(uri, mode: LaunchMode.externalApplication);
  }

  @override
  Widget build(BuildContext context) {
    final c = FlColors.of(context);

    return Scaffold(
      appBar: AppBar(
        title: const Text('Account & Verify'),
        actions: [
          IconButton(
            onPressed: widget.onToggleTheme,
            tooltip: 'Toggle theme',
            icon: Icon(widget.isDarkMode ? Icons.light_mode_outlined : Icons.dark_mode_outlined),
          ),
          IconButton(
            onPressed: widget.viewModel.signOut,
            tooltip: 'Sign out',
            icon: const Icon(Icons.logout_rounded),
          ),
        ],
      ),
      body: ListenableBuilder(
        listenable: widget.viewModel,
        builder: (context, _) {
          final vm = widget.viewModel;
          final status = vm.status;

          if (_country == null && vm.countries.isNotEmpty) {
            _country = vm.countries.first.code;
          }
          if (_category == null && vm.categories.isNotEmpty) {
            _category = vm.categories.first.code;
          }

          return RefreshIndicator(
            onRefresh: () => vm.load(accountType: _accountType, sync: true),
            child: ListView(
              padding: const EdgeInsets.fromLTRB(16, 8, 16, 36),
              children: [
                if (vm.error != null) ...[
                  FlNoticeBanner(message: vm.error!),
                  const SizedBox(height: 14),
                ],
                if (vm.notice != null) ...[
                  FlNoticeBanner(message: vm.notice!, kind: FlNoticeKind.success),
                  const SizedBox(height: 14),
                ],

                // Branded Verification & Security Hero Card
                Container(
                  padding: const EdgeInsets.all(18),
                  decoration: BoxDecoration(
                    color: const Color(0xFF163300),
                    borderRadius: BorderRadius.circular(24),
                  ),
                  child: Row(
                    children: [
                      Container(
                        width: 64,
                        height: 64,
                        padding: const EdgeInsets.all(8),
                        decoration: BoxDecoration(
                          color: const Color(0xFFE9F5DF),
                          borderRadius: BorderRadius.circular(16),
                        ),
                        child: const FlIllustration(name: 'security', height: 48),
                      ),
                      const SizedBox(width: 14),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text(
                              'MPC VAULT & COMPLIANCE',
                              style: TextStyle(
                                fontSize: 10,
                                fontWeight: FontWeight.w800,
                                letterSpacing: 1.1,
                                color: Color(0xFF9FE870),
                              ),
                            ),
                            const SizedBox(height: 4),
                            const Text(
                              'Verify once to unlock USD & EUR rails',
                              style: TextStyle(
                                fontSize: 15,
                                fontWeight: FontWeight.w800,
                                color: Color(0xFFF4FAEB),
                              ),
                            ),
                            const SizedBox(height: 6),
                            Wrap(
                              spacing: 6,
                              runSpacing: 6,
                              children: [
                                _StepChip(label: '1. Profile', done: status?.hasAccount == true),
                                _StepChip(label: '2. Terms', done: status?.tosStatus == 'accepted'),
                                _StepChip(label: '3. KYC', done: status?.kycStatus == 'approved'),
                              ],
                            ),
                            const SizedBox(height: 10),
                            ClipRRect(
                              borderRadius: BorderRadius.circular(999),
                              child: LinearProgressIndicator(
                                minHeight: 5,
                                value:
                                    ((status?.hasAccount == true ? 1 : 0) +
                                        (status?.tosStatus == 'accepted' ? 1 : 0) +
                                        (status?.kycStatus == 'approved' ? 1 : 0)) /
                                    3.0,
                                backgroundColor: const Color(0xFF2A4012),
                                valueColor: const AlwaysStoppedAnimation<Color>(Color(0xFF9FE870)),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 16),

                // Onboarding Card
                if (status == null || !status.hasAccount) ...[
                  FlCard(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Text(
                          'Create Due Account',
                          style: TextStyle(fontSize: 16, fontWeight: FontWeight.w800, color: c.ink),
                        ),
                        const SizedBox(height: 12),
                        SegmentedButton<String>(
                          segments: const [
                            ButtonSegment(value: 'individual', label: Text('Personal')),
                            ButtonSegment(value: 'business', label: Text('Business')),
                          ],
                          selected: {_accountType},
                          onSelectionChanged: (sel) {
                            final next = sel.first;
                            setState(() {
                              _accountType = next;
                              _category = null;
                            });
                            vm.loadCategories(next);
                          },
                        ),
                        const SizedBox(height: 12),
                        TextField(
                          controller: _nameCtrl,
                          onChanged: (_) => setState(() {}),
                          decoration: InputDecoration(
                            labelText: _accountType == 'business'
                                ? 'Legal entity name'
                                : 'Full name',
                            hintText: _accountType == 'business' ? 'Freight Co LLC' : 'Jane Doe',
                          ),
                        ),
                        const SizedBox(height: 12),
                        DropdownButtonFormField<String>(
                          initialValue: _country,
                          decoration: const InputDecoration(labelText: 'Country'),
                          items: [
                            for (final country in vm.countries)
                              DropdownMenuItem(
                                value: country.code,
                                child: Text('${country.name} (${country.code})'),
                              ),
                          ],
                          onChanged: (v) => setState(() => _country = v),
                        ),
                        const SizedBox(height: 12),
                        DropdownButtonFormField<String>(
                          initialValue: _category,
                          decoration: const InputDecoration(labelText: 'Category'),
                          items: [
                            for (final cat in vm.categories)
                              DropdownMenuItem(value: cat.code, child: Text(cat.name)),
                          ],
                          onChanged: (v) => setState(() => _category = v),
                        ),
                        const SizedBox(height: 16),
                        FilledButton(
                          onPressed:
                              vm.isLoading ||
                                  _country == null ||
                                  _category == null ||
                                  _nameCtrl.text.trim().isEmpty
                              ? null
                              : () => vm.submitOnboarding(
                                  accountType: _accountType,
                                  country: _country!,
                                  category: _category!,
                                  fullName: _nameCtrl.text.trim(),
                                ),
                          child: const Text('CREATE ACCOUNT'),
                        ),
                      ],
                    ),
                  ),
                ] else ...[
                  // Status & Verification Links
                  FlCard(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Text(
                              'Compliance & Verification',
                              style: TextStyle(
                                fontSize: 16,
                                fontWeight: FontWeight.w800,
                                color: c.ink,
                              ),
                            ),
                            FlStatusPill.fromStatus(status.kycStatus),
                          ],
                        ),
                        const SizedBox(height: 10),
                        Text(
                          'Account: ${status.accountType ?? 'individual'} · ${status.country ?? ''}',
                          style: TextStyle(fontSize: 13, color: c.muted),
                        ),
                        const SizedBox(height: 14),
                        Row(
                          children: [
                            Expanded(
                              child: OutlinedButton(
                                onPressed: () async {
                                  final url = status.tosUrl ?? await vm.fetchTosUrl();
                                  await _launchExternal(url);
                                },
                                child: Text('ToS: ${status.tosStatus}'),
                              ),
                            ),
                            const SizedBox(width: 10),
                            Expanded(
                              child: FilledButton(
                                onPressed: () async {
                                  final url = await vm.fetchKycUrl();
                                  await _launchExternal(url);
                                },
                                child: const Text('VERIFY KYC'),
                              ),
                            ),
                          ],
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 16),

                  // Wallets
                  FlSectionHeader(
                    title: 'Wallets (${vm.wallets.length})',
                    trailing: TextButton(
                      onPressed: vm.isLoading ? null : vm.provisionVaultWallet,
                      child: const Text('+ MPC Vault'),
                    ),
                  ),
                  const SizedBox(height: 8),
                  if (vm.wallets.isEmpty)
                    FlEmptyState(
                      icon: Icons.wallet_outlined,
                      illustration: 'wallet',
                      title: 'No settlement wallets',
                      subtitle: 'Provision a Due MPC Vault for 1-click treasury operations.',
                      action: OutlinedButton(
                        onPressed: vm.provisionVaultWallet,
                        child: const Text('Create MPC Vault'),
                      ),
                    )
                  else
                    for (final w in vm.wallets) ...[
                      FlCard(
                        child: Row(
                          children: [
                            Icon(Icons.shield_outlined, color: c.moss),
                            const SizedBox(width: 12),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    '${w.kind} · ${w.networkFamily.toUpperCase()}',
                                    style: TextStyle(
                                      fontSize: 13,
                                      fontWeight: FontWeight.w800,
                                      color: c.ink,
                                    ),
                                  ),
                                  Text(
                                    w.shortAddress,
                                    style: FlTheme.mono(fontSize: 12, color: c.muted),
                                  ),
                                ],
                              ),
                            ),
                            if (w.isPrimary)
                              const FlStatusPill(label: 'Primary', tone: FlNoticeKind.success),
                            IconButton(
                              onPressed: () {
                                HapticFeedback.lightImpact();
                                Clipboard.setData(ClipboardData(text: w.address));
                                ScaffoldMessenger.of(context).showSnackBar(
                                  const SnackBar(content: Text('Wallet address copied')),
                                );
                              },
                              tooltip: 'Copy address',
                              icon: Icon(Icons.copy_rounded, size: 17, color: c.moss),
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 8),
                    ],

                  const SizedBox(height: 12),
                  const FlSectionHeader(title: 'Open Virtual Accounts'),
                  const SizedBox(height: 8),
                  Row(
                    children: [
                      Expanded(
                        child: FlCard(
                          padding: const EdgeInsets.all(14),
                          onTap: vm.isLoading ? null : () => vm.openVirtualAccount('USD'),
                          child: Row(
                            children: [
                              const FlFlagAvatar(code: 'USD', size: 30),
                              const SizedBox(width: 10),
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      'USD Checking',
                                      style: TextStyle(
                                        fontSize: 13,
                                        fontWeight: FontWeight.w800,
                                        color: c.ink,
                                      ),
                                    ),
                                    Text(
                                      'ACH & Wire',
                                      style: TextStyle(fontSize: 11, color: c.muted),
                                    ),
                                  ],
                                ),
                              ),
                              Icon(Icons.add_circle_outline_rounded, size: 18, color: c.moss),
                            ],
                          ),
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: FlCard(
                          padding: const EdgeInsets.all(14),
                          onTap: vm.isLoading ? null : () => vm.openVirtualAccount('EUR'),
                          child: Row(
                            children: [
                              const FlFlagAvatar(code: 'EUR', size: 30),
                              const SizedBox(width: 10),
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      'EUR IBAN',
                                      style: TextStyle(
                                        fontSize: 13,
                                        fontWeight: FontWeight.w800,
                                        color: c.ink,
                                      ),
                                    ),
                                    Text('SEPA', style: TextStyle(fontSize: 11, color: c.muted)),
                                  ],
                                ),
                              ),
                              Icon(Icons.add_circle_outline_rounded, size: 18, color: c.moss),
                            ],
                          ),
                        ),
                      ),
                    ],
                  ),
                ],

                if (vm.fxMarkets.isNotEmpty) ...[
                  const SizedBox(height: 18),
                  const FlSectionHeader(title: 'Live FX Markets'),
                  const SizedBox(height: 8),
                  FlCard(
                    child: Column(
                      children: [
                        for (final m in vm.fxMarkets.take(4))
                          Padding(
                            padding: const EdgeInsets.symmetric(vertical: 6),
                            child: Row(
                              mainAxisAlignment: MainAxisAlignment.spaceBetween,
                              children: [
                                Row(
                                  children: [
                                    FlFlagAvatar(code: m.pair.split('/').first, size: 24),
                                    const SizedBox(width: 8),
                                    Text(
                                      m.pair,
                                      style: TextStyle(
                                        fontSize: 13,
                                        fontWeight: FontWeight.w700,
                                        color: c.ink,
                                      ),
                                    ),
                                  ],
                                ),
                                Text(
                                  m.rate.toStringAsFixed(4),
                                  style: FlTheme.mono(fontSize: 13, color: c.moss),
                                ),
                              ],
                            ),
                          ),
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

class _StepChip extends StatelessWidget {
  const _StepChip({required this.label, required this.done});

  final String label;
  final bool done;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: done ? const Color(0xFF9FE870) : const Color(0xFF2A4012),
        borderRadius: BorderRadius.circular(999),
      ),
      child: Text(
        label,
        style: TextStyle(
          fontSize: 10,
          fontWeight: FontWeight.w800,
          color: done ? const Color(0xFF163300) : const Color(0xFFC9E3AE),
        ),
      ),
    );
  }
}
