import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../theme/app_tokens.dart';

class FlLogo extends StatelessWidget {
  const FlLogo({super.key, this.size = 24});

  final double size;

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    return Image.asset(
      isDark
          ? 'assets/images/fl_logo_light.png'
          : 'assets/images/fl_logo_dark.png',
      height: size,
      fit: BoxFit.contain,
    );
  }
}

class FlCard extends StatelessWidget {
  const FlCard({
    super.key,
    required this.child,
    this.padding = const EdgeInsets.all(16),
    this.backgroundColor,
    this.onTap,
    this.borderRadius = 16,
  });

  final Widget child;
  final EdgeInsetsGeometry padding;
  final Color? backgroundColor;
  final VoidCallback? onTap;
  final double borderRadius;

  @override
  Widget build(BuildContext context) {
    final fl = context.fl;
    final card = Container(
      padding: padding,
      decoration: BoxDecoration(
        color: backgroundColor ?? fl.fog,
        borderRadius: BorderRadius.circular(borderRadius),
        border: Border.all(color: fl.line),
      ),
      child: child,
    );

    if (onTap == null) return card;
    return Material(
      color: Colors.transparent,
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(borderRadius),
        child: card,
      ),
    );
  }
}

class FlPillButton extends StatelessWidget {
  const FlPillButton({
    super.key,
    required this.label,
    required this.onPressed,
    this.icon,
    this.primary = true,
    this.loading = false,
    this.expand = false,
  });

  final String label;
  final VoidCallback? onPressed;
  final IconData? icon;
  final bool primary;
  final bool loading;
  final bool expand;

  @override
  Widget build(BuildContext context) {
    final fl = context.fl;
    final bg = primary ? fl.lime : fl.fog;
    final fg = primary ? fl.onLime : fl.ink;

    final child = loading
        ? SizedBox(
            width: 18,
            height: 18,
            child: CircularProgressIndicator(
              strokeWidth: 2,
              valueColor: AlwaysStoppedAnimation<Color>(fg),
            ),
          )
        : Row(
            mainAxisSize: MainAxisSize.min,
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              if (icon != null) ...[
                Icon(icon, size: 18, color: fg),
                const SizedBox(width: 8),
              ],
              Text(
                label,
                style: TextStyle(
                  color: fg,
                  fontWeight: FontWeight.w700,
                  fontSize: 14,
                ),
              ),
            ],
          );

    final button = FilledButton(
      onPressed: loading ? null : onPressed,
      style: FilledButton.styleFrom(
        backgroundColor: bg,
        foregroundColor: fg,
        disabledBackgroundColor: bg.withValues(alpha: 0.5),
        elevation: 0,
        padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
        shape: const StadiumBorder(),
        side: primary ? BorderSide.none : BorderSide(color: fl.line),
      ),
      child: child,
    );

    return expand ? SizedBox(width: double.infinity, child: button) : button;
  }
}

class StatusBadge extends StatelessWidget {
  const StatusBadge({super.key, required this.status, this.label});

  final String status;
  final String? label;

  @override
  Widget build(BuildContext context) {
    final fl = context.fl;
    final normalized = status.toLowerCase();

    Color accent = fl.muted;
    Color bg = fl.fog;
    if (normalized == 'active' ||
        normalized == 'approved' ||
        normalized == 'accepted' ||
        normalized == 'settled' ||
        normalized == 'completed') {
      accent = fl.success;
      bg = fl.spring;
    } else if (normalized == 'pending' ||
        normalized == 'provisioning' ||
        normalized == 'under_review' ||
        normalized == 'on_review' ||
        normalized == 'processing' ||
        normalized == 'incomplete' ||
        normalized == 'action_required') {
      accent = fl.warning;
      bg = fl.warning.withValues(alpha: 0.14);
    } else if (normalized == 'failed' ||
        normalized == 'rejected' ||
        normalized == 'deactivated' ||
        normalized == 'blocked') {
      accent = fl.danger;
      bg = fl.danger.withValues(alpha: 0.14);
    }

    final text = label ??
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
      child: Text(
        text,
        style: TextStyle(
          color: accent,
          fontSize: 11,
          fontWeight: FontWeight.w700,
        ),
      ),
    );
  }
}

class CopyFieldRow extends StatelessWidget {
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

  String get _displayValue {
    if (!mask || revealed || value.length <= 4) return value;
    final tail = value.substring(value.length - 4);
    return '•••• $tail';
  }

  @override
  Widget build(BuildContext context) {
    final fl = context.fl;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  label,
                  style: TextStyle(fontSize: 12, color: fl.muted),
                ),
                const SizedBox(height: 2),
                Text(
                  _displayValue,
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
          IconButton(
            tooltip: 'Copy $label',
            onPressed: value.isEmpty
                ? null
                : () async {
                    await Clipboard.setData(ClipboardData(text: value));
                    if (context.mounted) {
                      ScaffoldMessenger.of(context).showSnackBar(
                        SnackBar(
                          content: Text('$label copied'),
                          duration: const Duration(seconds: 2),
                        ),
                      );
                    }
                  },
            icon: Icon(Icons.copy_rounded, size: 18, color: fl.muted),
          ),
        ],
      ),
    );
  }
}
