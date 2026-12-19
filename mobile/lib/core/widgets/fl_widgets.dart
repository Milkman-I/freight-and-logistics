import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:flutter_svg/flutter_svg.dart';

import '../theme/app_tokens.dart';
import 'fl_icons.dart';

export 'fl_icons.dart';
export 'fl_motion.dart';

Future<bool> showFlConfirmDialog({
  required BuildContext context,
  required IconData icon,
  required String title,
  required String message,
  required String confirmLabel,
  String cancelLabel = 'Cancel',
  bool destructive = false,
}) async {
  final result = await showGeneralDialog<bool>(
    context: context,
    barrierDismissible: true,
    barrierLabel: 'Dismiss',
    barrierColor: Colors.black.withValues(alpha: 0.45),
    transitionDuration: const Duration(milliseconds: 220),
    pageBuilder: (ctx, _, _) {
      final fl = ctx.fl;
      final accent = destructive ? fl.danger : fl.moss;
      final accentBg = destructive
          ? fl.danger.withValues(alpha: 0.12)
          : fl.spring;
      return Center(
        child: Material(
          color: Colors.transparent,
          child: Container(
            width: 340,
            margin: const EdgeInsets.symmetric(horizontal: 24),
            padding: const EdgeInsets.fromLTRB(22, 24, 22, 20),
            decoration: BoxDecoration(
              color: fl.paper,
              borderRadius: BorderRadius.circular(24),
              border: Border.all(color: fl.line),
              boxShadow: [
                BoxShadow(
                  color: Colors.black.withValues(alpha: 0.18),
                  blurRadius: 28,
                  offset: const Offset(0, 12),
                ),
              ],
            ),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Container(
                  width: 52,
                  height: 52,
                  decoration: BoxDecoration(
                    color: accentBg,
                    shape: BoxShape.circle,
                  ),
                  child: Icon(icon, color: accent, size: 26),
                ),
                const SizedBox(height: 16),
                Text(
                  title,
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    fontSize: 18,
                    fontWeight: FontWeight.w800,
                    color: fl.ink,
                    letterSpacing: -0.3,
                  ),
                ),
                const SizedBox(height: 8),
                Text(
                  message,
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    fontSize: 13.5,
                    height: 1.45,
                    color: fl.muted,
                  ),
                ),
                const SizedBox(height: 22),
                Row(
                  children: [
                    Expanded(
                      child: OutlinedButton(
                        onPressed: () => Navigator.pop(ctx, false),
                        style: OutlinedButton.styleFrom(
                          foregroundColor: fl.ink,
                          side: BorderSide(color: fl.line, width: 1.2),
                          shape: const StadiumBorder(),
                          padding: const EdgeInsets.symmetric(vertical: 13),
                        ),
                        child: Text(
                          cancelLabel,
                          style: const TextStyle(fontWeight: FontWeight.w700),
                        ),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: FilledButton(
                        onPressed: () {
                          HapticFeedback.selectionClick();
                          Navigator.pop(ctx, true);
                        },
                        style: FilledButton.styleFrom(
                          backgroundColor: destructive ? fl.danger : fl.lime,
                          foregroundColor: destructive
                              ? Colors.white
                              : fl.onLime,
                          elevation: 0,
                          shape: const StadiumBorder(),
                          padding: const EdgeInsets.symmetric(vertical: 13),
                        ),
                        child: Text(
                          confirmLabel,
                          style: const TextStyle(fontWeight: FontWeight.w700),
                        ),
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ),
      );
    },
    transitionBuilder: (ctx, anim, _, child) {
      final curved = CurvedAnimation(parent: anim, curve: Curves.easeOutCubic);
      return FadeTransition(
        opacity: curved,
        child: ScaleTransition(
          scale: Tween<double>(begin: 0.92, end: 1.0).animate(curved),
          child: child,
        ),
      );
    },
  );
  return result == true;
}

class FlLogo extends StatelessWidget {
  const FlLogo({super.key, this.size = 24, this.light = false});

  final double size;

  /// When `true`, renders white `F`/`L` for dark emerald brand surfaces.
  final bool light;

  @override
  Widget build(BuildContext context) {
    final fl = context.fl;
    final letterColor = light ? Colors.white : fl.ink;
    final dotSize = size * 0.36;
    return Row(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.center,
      children: [
        Text.rich(
          TextSpan(
            children: [
              TextSpan(
                text: 'F',
                style: TextStyle(color: letterColor),
              ),
              TextSpan(
                text: '&',
                style: TextStyle(color: fl.lime),
              ),
              TextSpan(
                text: 'L',
                style: TextStyle(color: letterColor),
              ),
            ],
          ),
          style: TextStyle(
            fontSize: size,
            fontWeight: FontWeight.w900,
            letterSpacing: -size * 0.04,
            height: 1.0,
          ),
        ),
        SizedBox(width: size * 0.14),
        Container(
          width: dotSize,
          height: dotSize,
          margin: EdgeInsets.only(top: size * 0.32),
          decoration: BoxDecoration(color: fl.lime, shape: BoxShape.circle),
        ),
      ],
    );
  }
}

/// Reusable deep forest-green brand surface with optimized moonrise texture.
/// Avoids offscreen `Opacity` `saveLayer` passes by applying opacity directly on
/// `Image.asset` with `cacheWidth` downsampling.
class FlEmeraldSurface extends StatelessWidget {
  const FlEmeraldSurface({
    super.key,
    required this.child,
    this.borderRadius,
    this.imageOpacity = 0.22,
    this.imageAlignment = Alignment.center,
    this.boxShadow,
  });

  final Widget child;
  final BorderRadius? borderRadius;
  final double imageOpacity;
  final Alignment imageAlignment;
  final List<BoxShadow>? boxShadow;

  @override
  Widget build(BuildContext context) {
    final surface = DecoratedBox(
      decoration: BoxDecoration(
        gradient: const LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [Color(0xFF163300), Color(0xFF234B07)],
        ),
        borderRadius: borderRadius,
        boxShadow: boxShadow,
      ),
      child: Stack(
        fit: StackFit.passthrough,
        children: [
          Positioned.fill(
            child: Image.asset(
              'assets/images/emerald_moonrise.png',
              fit: BoxFit.cover,
              alignment: imageAlignment,
              cacheWidth: 900,
              filterQuality: FilterQuality.low,
              opacity: AlwaysStoppedAnimation(imageOpacity),
            ),
          ),
          child,
        ],
      ),
    );

    if (borderRadius == null) return surface;
    return ClipRRect(borderRadius: borderRadius!, child: surface);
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
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final card = Container(
      padding: padding,
      decoration: BoxDecoration(
        color: backgroundColor ?? (isDark ? fl.fog : Colors.white),
        borderRadius: BorderRadius.circular(borderRadius),
        border: Border.all(color: fl.line),
        boxShadow: isDark
            ? null
            : [
                BoxShadow(
                  color: fl.ink.withValues(alpha: 0.025),
                  blurRadius: 8,
                  offset: const Offset(0, 2),
                ),
              ],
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

class FlPillButton extends StatefulWidget {
  const FlPillButton({
    super.key,
    required this.label,
    required this.onPressed,
    this.icon,
    this.trailingIcon,
    this.primary = true,
    this.loading = false,
    this.expand = false,
    this.height = 52,
  });

  final String label;
  final VoidCallback? onPressed;
  final IconData? icon;
  final IconData? trailingIcon;
  final bool primary;
  final bool loading;
  final bool expand;
  final double height;

  @override
  State<FlPillButton> createState() => _FlPillButtonState();
}

class _FlPillButtonState extends State<FlPillButton> {
  bool _pressed = false;

  @override
  Widget build(BuildContext context) {
    final fl = context.fl;
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final disabled = widget.loading || widget.onPressed == null;
    final bg = widget.primary ? fl.lime : (isDark ? fl.fog : Colors.white);
    final fg = widget.primary ? fl.onLime : fl.ink;

    final content = widget.loading
        ? SizedBox(
            width: 20,
            height: 20,
            child: CircularProgressIndicator(
              strokeWidth: 2.2,
              valueColor: AlwaysStoppedAnimation<Color>(fg),
            ),
          )
        : Row(
            mainAxisSize: MainAxisSize.min,
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              if (widget.icon != null) ...[
                Icon(widget.icon, size: 19, color: fg),
                const SizedBox(width: 8),
              ],
              Text(
                widget.label,
                style: TextStyle(
                  color: fg,
                  fontWeight: FontWeight.w700,
                  fontSize: 15,
                  letterSpacing: -0.1,
                ),
              ),
              if (widget.trailingIcon != null) ...[
                const SizedBox(width: 8),
                Icon(widget.trailingIcon, size: 19, color: fg),
              ],
            ],
          );

    final button = Listener(
      onPointerDown: disabled ? null : (_) => setState(() => _pressed = true),
      onPointerUp: (_) => setState(() => _pressed = false),
      onPointerCancel: (_) => setState(() => _pressed = false),
      child: AnimatedScale(
        scale: _pressed ? 0.975 : 1.0,
        duration: const Duration(milliseconds: 110),
        curve: Curves.easeOutCubic,
        child: Container(
          height: widget.height,
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(999),
            boxShadow: disabled
                ? null
                : widget.primary
                ? [
                    BoxShadow(
                      color: fl.lime.withValues(alpha: 0.35),
                      blurRadius: 14,
                      offset: const Offset(0, 6),
                    ),
                  ]
                : isDark
                ? null
                : [
                    BoxShadow(
                      color: fl.ink.withValues(alpha: 0.04),
                      blurRadius: 10,
                      offset: const Offset(0, 3),
                    ),
                  ],
          ),
          child: FilledButton(
            onPressed: disabled
                ? null
                : () {
                    HapticFeedback.selectionClick();
                    widget.onPressed!();
                  },
            style: FilledButton.styleFrom(
              backgroundColor: bg,
              foregroundColor: fg,
              disabledBackgroundColor: bg.withValues(alpha: 0.45),
              elevation: 0,
              minimumSize: Size(0, widget.height),
              padding: const EdgeInsets.symmetric(horizontal: 22),
              shape: const StadiumBorder(),
              side: widget.primary
                  ? BorderSide.none
                  : BorderSide(color: fl.line, width: 1.2),
            ),
            child: content,
          ),
        ),
      ),
    );

    return widget.expand
        ? SizedBox(width: double.infinity, child: button)
        : button;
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
    final fl = context.fl;
    return Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        border: Border.all(color: fl.line),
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
    final tail = widget.value.substring(widget.value.length - 4);
    return '•••• $tail';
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
