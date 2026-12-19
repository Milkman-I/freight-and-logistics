import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../theme/app_tokens.dart';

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
