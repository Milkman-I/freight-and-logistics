import 'package:material_ui/material_ui.dart';

import '../theme/app_tokens.dart';

class FlLogo extends StatelessWidget {
  const FlLogo({super.key, this.size = 24, this.light = false});

  final double size;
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

/// Deep forest-green brand surface with optimized moonrise texture.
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
