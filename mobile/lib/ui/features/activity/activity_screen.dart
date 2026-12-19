import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/fl_widgets.dart';
import '../../../data/models/money_models.dart';
import '../../state/app_state.dart';

class ActivityScreen extends StatefulWidget {
  const ActivityScreen({super.key});

  @override
  State<ActivityScreen> createState() => _ActivityScreenState();
}

class _ActivityScreenState extends State<ActivityScreen> {
  String _filter = 'all';

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();
    final fl = context.fl;
    final filtered = state.transfers.where((t) {
      if (_filter == 'in') return t.direction == 'in';
      if (_filter == 'out') return t.direction == 'out';
      return true;
    }).toList();

    return Scaffold(
      appBar: AppBar(title: const Text('Activity')),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 4, 20, 12),
            child: SegmentedButton<String>(
              segments: const [
                ButtonSegment(value: 'all', label: Text('All')),
                ButtonSegment(value: 'in', label: Text('Inbound')),
                ButtonSegment(value: 'out', label: Text('Outbound')),
              ],
              selected: {_filter},
              onSelectionChanged: (s) => setState(() => _filter = s.first),
            ),
          ),
          Expanded(
            child: RefreshIndicator(
              color: fl.ink,
              backgroundColor: fl.lime,
              onRefresh: () => state.refreshDashboard(sync: true),
              child: filtered.isEmpty
                  ? ListView(
                      padding: const EdgeInsets.all(20),
                      children: const [
                        EmptyStateCard(
                          icon: Icons.receipt_long_outlined,
                          svgAsset: 'assets/svg/transfer_money.svg',
                          title: 'No matching transfers',
                          subtitle: 'Pull down to refresh or switch your filter above.',
                        ),
                      ],
                    )
                  : ListView.separated(
                      padding: const EdgeInsets.fromLTRB(20, 4, 20, 108),
                      itemCount: filtered.length,
                      separatorBuilder: (_, _) => const SizedBox(height: 10),
                      itemBuilder: (context, index) {
                        final t = filtered[index];
                        final isIn = t.direction == 'in';
                        return FlCard(
                          onTap: () => _showDetail(context, t),
                          padding: const EdgeInsets.all(14),
                          child: Row(
                            children: [
                              CircleAvatar(
                                backgroundColor: isIn ? fl.spring : fl.paper,
                                child: Icon(
                                  isIn
                                      ? Icons.south_west_rounded
                                      : Icons.north_east_rounded,
                                  color: isIn ? fl.success : fl.ink,
                                  size: 18,
                                ),
                              ),
                              const SizedBox(width: 12),
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      t.counterparty.isNotEmpty
                                          ? t.counterparty
                                          : t.description,
                                      maxLines: 1,
                                      overflow: TextOverflow.ellipsis,
                                      style: TextStyle(
                                        fontWeight: FontWeight.w700,
                                        color: fl.ink,
                                      ),
                                    ),
                                    const SizedBox(height: 2),
                                    Row(
                                      children: [
                                        if (t.rail != null &&
                                            t.rail!.isNotEmpty) ...[
                                          RailIconSvg(
                                            railOrSchema: t.rail!,
                                            size: 14,
                                          ),
                                          const SizedBox(width: 4),
                                        ],
                                        Flexible(
                                          child: Text(
                                            '${t.rail ?? t.category} • ${t.createdAt.split('T').first}',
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
                                  ],
                                ),
                              ),
                              Column(
                                crossAxisAlignment: CrossAxisAlignment.end,
                                children: [
                                  Text(
                                    '${isIn ? '+' : '-'}${t.amount.toStringAsFixed(2)} ${t.currency}',
                                    style: TextStyle(
                                      fontWeight: FontWeight.w700,
                                      color: isIn ? fl.success : fl.ink,
                                      fontFeatures: const [
                                        FontFeature.tabularFigures(),
                                      ],
                                    ),
                                  ),
                                  const SizedBox(height: 4),
                                  StatusBadge(status: t.status),
                                ],
                              ),
                            ],
                          ),
                        );
                      },
                    ),
            ),
          ),
        ],
      ),
    );
  }

  void _showDetail(BuildContext context, TransferRow t) {
    final fl = context.fl;
    final isIn = t.direction == 'in';
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      builder: (_) => Padding(
        padding: const EdgeInsets.fromLTRB(20, 4, 20, 28),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                CircleAvatar(
                  radius: 22,
                  backgroundColor: isIn ? fl.spring : fl.fog,
                  child: Icon(
                    isIn ? Icons.south_west_rounded : Icons.north_east_rounded,
                    color: isIn ? fl.success : fl.ink,
                    size: 20,
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '${isIn ? '+' : '-'}${t.amount.toStringAsFixed(2)} ${t.currency}',
                        style: TextStyle(
                          fontSize: 22,
                          fontWeight: FontWeight.w800,
                          color: isIn ? fl.success : fl.ink,
                          fontFeatures: const [FontFeature.tabularFigures()],
                        ),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        isIn ? 'Inbound transfer' : 'Outbound transfer',
                        style: TextStyle(fontSize: 12, color: fl.muted),
                      ),
                    ],
                  ),
                ),
                StatusBadge(status: t.status),
              ],
            ),
            const SizedBox(height: 16),
            FlCard(
              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
              child: Column(
                children: [
                  CopyFieldRow(label: 'Transfer ID', value: t.dueTransferId),
                  const Divider(),
                  CopyFieldRow(
                    label: 'Counterparty',
                    value: t.counterparty.isNotEmpty
                        ? t.counterparty
                        : t.description,
                  ),
                  if (t.rail != null && t.rail!.isNotEmpty) ...[
                    const Divider(),
                    CopyFieldRow(label: 'Rail', value: t.rail!),
                  ],
                  const Divider(),
                  CopyFieldRow(
                    label: 'Fee',
                    value: '${t.fee.toStringAsFixed(2)} ${t.currency}',
                  ),
                  if (t.appFee > 0) ...[
                    const Divider(),
                    CopyFieldRow(
                      label: 'App Fee',
                      value: '${t.appFee.toStringAsFixed(2)} ${t.currency}',
                    ),
                  ],
                  if (t.fxRate != null) ...[
                    const Divider(),
                    CopyFieldRow(
                      label: 'FX Rate',
                      value: t.fxRate!.toStringAsFixed(4),
                    ),
                  ],
                  const Divider(),
                  CopyFieldRow(label: 'Created', value: t.createdAt),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
