import 'package:fandl_mobile/data/models/money_models.dart';
import 'package:fandl_mobile/ui/core/theme/fl_colors.dart';
import 'package:fandl_mobile/ui/core/theme/fl_theme.dart';
import 'package:fandl_mobile/ui/core/widgets/fl_flag_avatar.dart';
import 'package:fandl_mobile/ui/core/widgets/fl_widgets.dart';
import 'package:flutter/services.dart';
import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';

import '../view_models/activity_view_model.dart';

class ActivityView extends StatefulWidget {
  const ActivityView({super.key, required this.viewModel});

  final ActivityViewModel viewModel;

  @override
  State<ActivityView> createState() => _ActivityViewState();
}

class _ActivityViewState extends State<ActivityView> {
  final _searchCtrl = TextEditingController();

  @override
  void initState() {
    super.initState();
    Future.microtask(() => widget.viewModel.load());
  }

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  String _formatDate(String iso) {
    final parsed = DateTime.tryParse(iso);
    if (parsed == null) return iso.split('T').first;
    return DateFormat('MMM d, yyyy').format(parsed.toLocal());
  }

  void _showReceiptSheet(TransferModel t) {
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
                  FlFlagAvatar(code: t.currency, size: 38),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          t.counterparty.isNotEmpty ? t.counterparty : t.description,
                          style: TextStyle(fontSize: 16, fontWeight: FontWeight.w800, color: c.ink),
                        ),
                        Text(
                          t.isIncoming ? 'Incoming collection' : 'Outgoing payout',
                          style: TextStyle(fontSize: 12, color: c.muted),
                        ),
                      ],
                    ),
                  ),
                  FlStatusPill.fromStatus(t.status),
                ],
              ),
              const SizedBox(height: 16),
              Container(
                padding: const EdgeInsets.symmetric(vertical: 14, horizontal: 16),
                decoration: BoxDecoration(
                  color: t.isIncoming ? c.spring : c.fog,
                  borderRadius: BorderRadius.circular(18),
                ),
                child: Column(
                  children: [
                    Text(
                      '${t.isIncoming ? '+' : '-'}${t.amountMajor.toStringAsFixed(2)} ${t.currency}',
                      textAlign: TextAlign.center,
                      style: FlTheme.mono(
                        fontSize: 28,
                        fontWeight: FontWeight.w800,
                        color: t.isIncoming ? c.moss : c.ink,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(_formatDate(t.createdAt), style: TextStyle(fontSize: 12, color: c.muted)),
                  ],
                ),
              ),
              const SizedBox(height: 12),
              Container(
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: c.fog,
                  borderRadius: BorderRadius.circular(18),
                  border: Border.all(color: c.line),
                ),
                child: Column(
                  children: [
                    _ReceiptRow(
                      label: 'Amount',
                      value:
                          '${t.isIncoming ? '+' : '-'}${t.amountMajor.toStringAsFixed(2)} ${t.currency}',
                    ),
                    _ReceiptRow(label: 'Rail', value: t.rail ?? 'base'),
                    _ReceiptRow(label: 'Date', value: _formatDate(t.createdAt)),
                    if (t.dueTransferId.isNotEmpty)
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Text('Transfer ID', style: TextStyle(fontSize: 12, color: c.muted)),
                          GestureDetector(
                            onTap: () {
                              HapticFeedback.lightImpact();
                              Clipboard.setData(ClipboardData(text: t.dueTransferId));
                              Navigator.pop(ctx);
                              ScaffoldMessenger.of(
                                context,
                              ).showSnackBar(const SnackBar(content: Text('Transfer ID copied')));
                            },
                            child: Row(
                              children: [
                                Text(
                                  t.dueTransferId.length > 14
                                      ? '${t.dueTransferId.substring(0, 12)}…'
                                      : t.dueTransferId,
                                  style: FlTheme.mono(fontSize: 12, color: c.moss),
                                ),
                                const SizedBox(width: 4),
                                Icon(Icons.copy_rounded, size: 14, color: c.moss),
                              ],
                            ),
                          ),
                        ],
                      ),
                  ],
                ),
              ),
              const SizedBox(height: 14),
              OutlinedButton(onPressed: () => Navigator.pop(ctx), child: const Text('Done')),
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
        title: const Text('Activity'),
        actions: [
          IconButton(
            onPressed: () => widget.viewModel.load(sync: true),
            icon: const Icon(Icons.sync_rounded),
          ),
        ],
      ),
      body: ListenableBuilder(
        listenable: widget.viewModel,
        builder: (context, _) {
          final vm = widget.viewModel;
          final items = vm.filteredTransfers;

          return RefreshIndicator(
            onRefresh: () => vm.load(sync: true),
            child: ListView(
              padding: const EdgeInsets.fromLTRB(16, 8, 16, 32),
              children: [
                TextField(
                  controller: _searchCtrl,
                  onChanged: (v) {
                    setState(() {});
                    vm.setQuery(v);
                  },
                  decoration: InputDecoration(
                    hintText: 'Search counterparty, currency, or status…',
                    prefixIcon: const Icon(Icons.search_rounded),
                    suffixIcon: _searchCtrl.text.isNotEmpty
                        ? IconButton(
                            onPressed: () {
                              _searchCtrl.clear();
                              setState(() {});
                              vm.setQuery('');
                            },
                            icon: const Icon(Icons.close_rounded, size: 18),
                          )
                        : null,
                  ),
                ),
                const SizedBox(height: 12),
                Wrap(
                  spacing: 8,
                  children: [
                    ChoiceChip(
                      label: Text('All (${vm.transfers.length})'),
                      selected: vm.filter == 'all',
                      onSelected: (_) => vm.setFilter('all'),
                    ),
                    ChoiceChip(
                      label: Text('Incoming (${vm.transfers.where((t) => t.isIncoming).length})'),
                      selected: vm.filter == 'in',
                      onSelected: (_) => vm.setFilter('in'),
                    ),
                    ChoiceChip(
                      label: Text('Outgoing (${vm.transfers.where((t) => !t.isIncoming).length})'),
                      selected: vm.filter == 'out',
                      onSelected: (_) => vm.setFilter('out'),
                    ),
                  ],
                ),
                const SizedBox(height: 14),
                if (vm.error != null) ...[
                  FlNoticeBanner(message: vm.error!),
                  const SizedBox(height: 14),
                ],
                if (vm.isLoading && items.isEmpty) ...[
                  const FlShimmerBox(height: 68),
                  const SizedBox(height: 10),
                  const FlShimmerBox(height: 68),
                  const SizedBox(height: 10),
                  const FlShimmerBox(height: 68),
                ] else if (items.isEmpty)
                  const FlEmptyState(
                    icon: Icons.receipt_long_outlined,
                    illustration: 'empty_activity',
                    title: 'No matching transfers',
                    subtitle: 'Transfers and settled collections will appear here.',
                  )
                else
                  FlCard(
                    padding: EdgeInsets.zero,
                    child: ListView.separated(
                      shrinkWrap: true,
                      physics: const NeverScrollableScrollPhysics(),
                      itemCount: items.length,
                      separatorBuilder: (_, _) => const Divider(),
                      itemBuilder: (context, idx) {
                        final t = items[idx];
                        return ListTile(
                          onTap: () {
                            HapticFeedback.selectionClick();
                            _showReceiptSheet(t);
                          },
                          leading: CircleAvatar(
                            backgroundColor: t.isIncoming ? c.spring : c.fog,
                            child: Icon(
                              t.isIncoming ? Icons.south_west_rounded : Icons.north_east_rounded,
                              size: 18,
                              color: c.ink,
                            ),
                          ),
                          title: Text(
                            t.counterparty.isNotEmpty ? t.counterparty : t.description,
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
                                FlStatusPill.fromStatus(t.status),
                                if (t.rail != null) ...[
                                  const SizedBox(width: 6),
                                  Text(t.rail!, style: TextStyle(fontSize: 11, color: c.muted)),
                                ],
                              ],
                            ),
                          ),
                          trailing: Text(
                            '${t.isIncoming ? '+' : '-'}${t.amountMajor.toStringAsFixed(2)} ${t.currency}',
                            style: FlTheme.mono(
                              fontSize: 13,
                              fontWeight: FontWeight.w700,
                              color: t.isIncoming ? c.moss : c.ink,
                            ),
                          ),
                        );
                      },
                    ),
                  ),
              ],
            ),
          );
        },
      ),
    );
  }
}

class _ReceiptRow extends StatelessWidget {
  const _ReceiptRow({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    final c = FlColors.of(context);
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(label, style: TextStyle(fontSize: 12, color: c.muted)),
          Text(value, style: FlTheme.mono(fontSize: 12, color: c.ink)),
        ],
      ),
    );
  }
}
