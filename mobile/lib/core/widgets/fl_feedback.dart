import 'package:flutter/services.dart';
import 'package:flutter_svg/flutter_svg.dart';
import 'package:material_ui/material_ui.dart';

import '../theme/app_tokens.dart';
import 'fl_widgets.dart';

class StatusBadge extends StatelessWidget {
  const StatusBadge({super.key, required this.status, this.label});

  final String status;
  final String? label;

  @override
  Widget build(BuildContext context) {
    final fl = context.fl;
    final (accent, bg) = switch (status.toLowerCase()) {
      'active' ||
      'approved' ||
      'accepted' ||
      'settled' ||
      'completed' => (fl.success, fl.spring),
      'pending' ||
      'provisioning' ||
      'under_review' ||
      'on_review' ||
      'processing' ||
      'incomplete' ||
      'action_required' => (fl.warning, fl.warning.withValues(alpha: 0.14)),
      'failed' ||
      'rejected' ||
      'deactivated' ||
      'blocked' => (fl.danger, fl.danger.withValues(alpha: 0.14)),
      _ => (fl.muted, fl.fog),
    };

    final text =
        label ??
        status
            .replaceAll('_', ' ')
            .split(' ')
            .where((w) => w.isNotEmpty)
            .map((w) => '${w[0].toUpperCase()}${w.substring(1)}')
            .join(' ');

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: accent.withValues(alpha: 0.25)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(
            width: 6,
            height: 6,
            decoration: BoxDecoration(color: accent, shape: BoxShape.circle),
          ),
          const SizedBox(width: 6),
          Text(
            text,
            style: TextStyle(
              color: accent,
              fontSize: 11,
              fontWeight: FontWeight.w700,
            ),
          ),
        ],
      ),
    );
  }
}

class CurrencyBadge extends StatelessWidget {
  const CurrencyBadge({super.key, required this.code, this.size = 36});

  final String code;
  final double size;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        border: Border.all(color: context.fl.line),
      ),
      child: CurrencyFlagSvg(currency: code, size: size),
    );
  }
}

class EmptyStateCard extends StatelessWidget {
  const EmptyStateCard({
    super.key,
    required this.icon,
    required this.title,
    required this.subtitle,
    this.svgAsset,
    this.actionLabel,
    this.onAction,
  });

  final IconData icon;
  final String title;
  final String subtitle;
  final String? svgAsset;
  final String? actionLabel;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) {
    final fl = context.fl;
    return FlCard(
      padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 24),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (svgAsset != null)
            SizedBox(
              height: 112,
              child: SvgPicture.asset(
                svgAsset!,
                fit: BoxFit.contain,
                semanticsLabel: title,
              ),
            )
          else
            Container(
              width: 52,
              height: 52,
              decoration: BoxDecoration(
                color: fl.spring,
                shape: BoxShape.circle,
              ),
              child: Icon(icon, color: fl.moss, size: 24),
            ),
          const SizedBox(height: 14),
          Text(
            title,
            textAlign: TextAlign.center,
            style: TextStyle(
              fontSize: 15,
              fontWeight: FontWeight.w700,
              color: fl.ink,
            ),
          ),
          const SizedBox(height: 6),
          Text(
            subtitle,
            textAlign: TextAlign.center,
            style: TextStyle(fontSize: 13, color: fl.muted, height: 1.4),
          ),
          if (actionLabel != null && onAction != null) ...[
            const SizedBox(height: 16),
            FlPillButton(
              label: actionLabel!,
              onPressed: onAction,
              primary: false,
            ),
          ],
        ],
      ),
    );
  }
}

class CopyFieldRow extends StatefulWidget {
  const CopyFieldRow({
    super.key,
    required this.label,
    required this.value,
    this.mask = false,
    this.revealed = true,
  });

  final String label;
  final String value;
  final bool mask;
  final bool revealed;

  @override
  State<CopyFieldRow> createState() => _CopyFieldRowState();
}

class _CopyFieldRowState extends State<CopyFieldRow> {
  bool _copied = false;

  String get _displayValue {
    if (!widget.mask || widget.revealed || widget.value.length <= 4) {
      return widget.value;
    }
    return '•••• ${widget.value.substring(widget.value.length - 4)}';
  }

  Future<void> _copy() async {
    if (widget.value.isEmpty) return;
    await Clipboard.setData(ClipboardData(text: widget.value));
    await HapticFeedback.lightImpact();
    if (!mounted) return;
    setState(() => _copied = true);
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text('${widget.label} copied'),
        duration: const Duration(seconds: 2),
      ),
    );
    await Future<void>.delayed(const Duration(seconds: 2));
    if (mounted) setState(() => _copied = false);
  }

  @override
  Widget build(BuildContext context) {
    final fl = context.fl;
    return InkWell(
      onTap: widget.value.isEmpty ? null : _copy,
      borderRadius: BorderRadius.circular(10),
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 8, horizontal: 4),
        child: Row(
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    widget.label,
                    style: TextStyle(fontSize: 12, color: fl.muted),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    _displayValue,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      fontSize: 14,
                      fontWeight: FontWeight.w600,
                      color: fl.ink,
                      fontFeatures: const [FontFeature.tabularFigures()],
                    ),
                  ),
                ],
              ),
            ),
            AnimatedSwitcher(
              duration: const Duration(milliseconds: 180),
              child: Icon(
                _copied ? Icons.check_rounded : Icons.copy_rounded,
                key: ValueKey(_copied),
                size: 18,
                color: _copied ? fl.success : fl.muted,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// Consistent inline error or warning banner used across forms and screens.
class FlErrorBanner extends StatelessWidget {
  const FlErrorBanner({
    super.key,
    required this.message,
    this.isWarning = false,
    this.actionLabel,
    this.onAction,
  });

  final String message;
  final bool isWarning;
  final String? actionLabel;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) {
    final fl = context.fl;
    final accent = isWarning ? fl.warning : fl.danger;
    return FlCard(
      backgroundColor: accent.withValues(alpha: 0.1),
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      child: Row(
        children: [
          Icon(
            isWarning
                ? Icons.info_outline_rounded
                : Icons.error_outline_rounded,
            color: accent,
            size: 18,
          ),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              message,
              style: TextStyle(
                color: isWarning ? fl.ink : fl.danger,
                fontSize: 13,
                fontWeight: FontWeight.w500,
              ),
            ),
          ),
          if (actionLabel != null && onAction != null)
            TextButton(
              onPressed: onAction,
              child: Text(
                actionLabel!,
                style: TextStyle(color: accent, fontWeight: FontWeight.w700),
              ),
            ),
        ],
      ),
    );
  }
}
