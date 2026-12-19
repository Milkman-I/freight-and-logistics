import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/fl_widgets.dart';

enum AccountsTab { virtualAccounts, wallets, recipients }

class DepositSummaryCard extends StatelessWidget {
  const DepositSummaryCard({
    super.key,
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

class AccountsPillSwitcher extends StatelessWidget {
  const AccountsPillSwitcher({
    super.key,
    required this.selected,
    required this.onChanged,
  });

  final AccountsTab selected;
  final ValueChanged<AccountsTab> onChanged;

  @override
  Widget build(BuildContext context) {
    final fl = context.fl;
    final alignment = switch (selected) {
      AccountsTab.virtualAccounts => Alignment.centerLeft,
      AccountsTab.wallets => Alignment.center,
      AccountsTab.recipients => Alignment.centerRight,
    };
    const items = [
      (AccountsTab.virtualAccounts, 'Virtual'),
      (AccountsTab.wallets, 'Wallets'),
      (AccountsTab.recipients, 'Recipients'),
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
              for (final (tab, label) in items)
                Expanded(
                  child: InkWell(
                    onTap: () {
                      HapticFeedback.selectionClick();
                      onChanged(tab);
                    },
                    borderRadius: BorderRadius.circular(999),
                    splashColor: Colors.transparent,
                    highlightColor: Colors.transparent,
                    child: Center(
                      child: AnimatedDefaultTextStyle(
                        duration: const Duration(milliseconds: 200),
                        style: TextStyle(
                          fontSize: 13,
                          fontWeight: selected == tab
                              ? FontWeight.w700
                              : FontWeight.w500,
                          color: selected == tab ? fl.paper : fl.muted,
                        ),
                        child: Text(label),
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
