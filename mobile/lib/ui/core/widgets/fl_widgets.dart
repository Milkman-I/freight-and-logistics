import 'package:fandl_mobile/ui/core/widgets/fl_illustration.dart';
import 'package:material_ui/material_ui.dart';

import '../theme/fl_colors.dart';

enum FlNoticeKind { info, success, error }

class FlCard extends StatelessWidget {
  const FlCard({
    super.key,
    required this.child,
    this.padding = const EdgeInsets.all(18),
    this.color,
    this.borderColor,
    this.onTap,
    this.radius = 24,
  });

  final Widget child;
  final EdgeInsetsGeometry padding;
  final Color? color;
  final Color? borderColor;
  final VoidCallback? onTap;
  final double radius;

  @override
  Widget build(BuildContext context) {
    final c = FlColors.of(context);
    final isLight = Theme.of(context).brightness == Brightness.light;
    final box = BoxDecoration(
      color: color ?? c.paper,
      borderRadius: BorderRadius.circular(radius),
      border: Border.all(color: borderColor ?? c.line),
      boxShadow: isLight
          ? const [BoxShadow(color: Color(0x08163300), blurRadius: 14, offset: Offset(0, 4))]
          : null,
    );

    if (onTap == null) {
      return Container(padding: padding, decoration: box, child: child);
    }

    return Container(
      decoration: box,
      child: Material(
        color: Colors.transparent,
        borderRadius: BorderRadius.circular(radius),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: onTap,
          child: Padding(padding: padding, child: child),
        ),
      ),
    );
  }
}

class FlStatusPill extends StatelessWidget {
  const FlStatusPill({super.key, required this.label, this.tone = FlNoticeKind.info});

  final String label;
  final FlNoticeKind tone;

  factory FlStatusPill.fromStatus(String status) {
    final s = status.trim().toLowerCase();
    final formatted = _formatStatus(status);
    if (s == 'approved' ||
        s == 'active' ||
        s == 'settled' ||
        s == 'completed' ||
        s == 'accepted' ||
        s == 'payment_processed') {
      return FlStatusPill(label: formatted, tone: FlNoticeKind.success);
    }
    if (s == 'failed' || s == 'rejected' || s == 'deactivated' || s == 'cancelled') {
      return FlStatusPill(label: formatted, tone: FlNoticeKind.error);
    }
    return FlStatusPill(label: formatted, tone: FlNoticeKind.info);
  }

  static String _formatStatus(String raw) {
    final s = raw.trim().toLowerCase();
    switch (s) {
      case 'payment_processed':
        return 'Processed';
      case 'pending_review':
        return 'Pending review';
      case 'not_started':
        return 'Not started';
      default:
        if (!raw.contains('_')) return raw;
        final clean = raw.replaceAll('_', ' ').trim();
        if (clean.isEmpty) return raw;
        return clean[0].toUpperCase() + clean.substring(1);
    }
  }

  @override
  Widget build(BuildContext context) {
    final c = FlColors.of(context);
    final (bg, fg) = switch (tone) {
      FlNoticeKind.success => (c.spring, c.moss),
      FlNoticeKind.error => (c.danger.withValues(alpha: 0.12), c.danger),
      FlNoticeKind.info => (c.fog, c.muted),
    };

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(999)),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(
            width: 6,
            height: 6,
            decoration: BoxDecoration(color: fg, shape: BoxShape.circle),
          ),
          const SizedBox(width: 6),
          Text(
            label,
            style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: fg),
          ),
        ],
      ),
    );
  }
}

class FlNoticeBanner extends StatelessWidget {
  const FlNoticeBanner({
    super.key,
    required this.message,
    this.kind = FlNoticeKind.error,
    this.onDismiss,
  });

  final String message;
  final FlNoticeKind kind;
  final VoidCallback? onDismiss;

  @override
  Widget build(BuildContext context) {
    final c = FlColors.of(context);
    final (bg, border, fg, icon) = switch (kind) {
      FlNoticeKind.success => (
        c.spring,
        c.moss.withValues(alpha: 0.35),
        c.ink,
        Icons.check_circle_outline,
      ),
      FlNoticeKind.error => (
        c.danger.withValues(alpha: 0.1),
        c.danger.withValues(alpha: 0.35),
        c.danger,
        Icons.error_outline,
      ),
      FlNoticeKind.info => (c.fog, c.line, c.ink, Icons.info_outline),
    };

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: border),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: 18, color: fg),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              message,
              style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: fg),
            ),
          ),
          if (onDismiss != null)
            IconButton(
              onPressed: onDismiss,
              icon: Icon(Icons.close, size: 16, color: fg),
              padding: EdgeInsets.zero,
              constraints: const BoxConstraints(),
            ),
        ],
      ),
    );
  }
}

class FlSectionHeader extends StatelessWidget {
  const FlSectionHeader({super.key, required this.title, this.trailing});

  final String title;
  final Widget? trailing;

  @override
  Widget build(BuildContext context) {
    final c = FlColors.of(context);
    return Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      children: [
        Text(
          title,
          style: TextStyle(
            fontSize: 16,
            fontWeight: FontWeight.w800,
            letterSpacing: -0.3,
            color: c.ink,
          ),
        ),
        ?trailing,
      ],
    );
  }
}

class FlEmptyState extends StatelessWidget {
  const FlEmptyState({
    super.key,
    required this.icon,
    required this.title,
    required this.subtitle,
    this.illustration,
    this.action,
  });

  final IconData icon;
  final String title;
  final String subtitle;
  final String? illustration;
  final Widget? action;

  @override
  Widget build(BuildContext context) {
    final c = FlColors.of(context);
    return FlCard(
      child: Column(
        children: [
          if (illustration != null)
            Container(
              width: double.infinity,
              padding: const EdgeInsets.symmetric(vertical: 14),
              decoration: BoxDecoration(color: c.fog, borderRadius: BorderRadius.circular(18)),
              child: FlIllustration(name: illustration!, height: 112),
            )
          else
            Container(
              width: 48,
              height: 48,
              decoration: BoxDecoration(color: c.spring, borderRadius: BorderRadius.circular(14)),
              child: Icon(icon, color: c.ink, size: 22),
            ),
          const SizedBox(height: 12),
          Text(
            title,
            textAlign: TextAlign.center,
            style: TextStyle(fontSize: 15, fontWeight: FontWeight.w800, color: c.ink),
          ),
          const SizedBox(height: 4),
          Text(
            subtitle,
            textAlign: TextAlign.center,
            style: TextStyle(fontSize: 13, color: c.muted),
          ),
          if (action != null) ...[const SizedBox(height: 14), action!],
        ],
      ),
    );
  }
}

class FlShimmerBox extends StatefulWidget {
  const FlShimmerBox({super.key, this.width = double.infinity, this.height = 72, this.radius = 20});

  final double width;
  final double height;
  final double radius;

  @override
  State<FlShimmerBox> createState() => _FlShimmerBoxState();
}

class _FlShimmerBoxState extends State<FlShimmerBox> with SingleTickerProviderStateMixin {
  late final AnimationController _controller;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(vsync: this, duration: const Duration(milliseconds: 1300))
      ..repeat();
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final c = FlColors.of(context);
    return AnimatedBuilder(
      animation: _controller,
      builder: (context, _) {
        final sweep = _controller.value * 2 - 1;
        return Container(
          width: widget.width,
          height: widget.height,
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(widget.radius),
            border: Border.all(color: c.line),
            gradient: LinearGradient(
              begin: Alignment(-1.0 + sweep, -0.3),
              end: Alignment(1.0 + sweep, 0.3),
              colors: [c.fog, c.paper, c.fog],
              stops: const [0.1, 0.5, 0.9],
            ),
          ),
        );
      },
    );
  }
}
