import 'package:material_ui/material_ui.dart';

import '../theme/app_tokens.dart';

export 'fl_brand.dart';
export 'fl_buttons.dart';
export 'fl_dialogs.dart';
export 'fl_feedback.dart';
export 'fl_icons.dart';
export 'fl_motion.dart';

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
      child: Material(type: MaterialType.transparency, child: child),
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
