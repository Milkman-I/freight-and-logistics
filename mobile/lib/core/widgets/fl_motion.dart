import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';

/// Subtle slide + fade entrance animation for cards, headers, and sections.
class FlSlideFadeIn extends StatefulWidget {
  const FlSlideFadeIn({
    super.key,
    required this.child,
    this.delay = Duration.zero,
    this.duration = const Duration(milliseconds: 380),
    this.offsetY = 18,
    this.offsetX = 0,
  });

  final Widget child;
  final Duration delay;
  final Duration duration;
  final double offsetY;
  final double offsetX;

  @override
  State<FlSlideFadeIn> createState() => _FlSlideFadeInState();
}

class _FlSlideFadeInState extends State<FlSlideFadeIn>
    with SingleTickerProviderStateMixin {
  late final AnimationController _ctrl = AnimationController(
    vsync: this,
    duration: widget.duration,
  );
  late final Animation<double> _opacity = CurvedAnimation(
    parent: _ctrl,
    curve: Curves.easeOutCubic,
  );

  bool _started = false;

  @override
  void initState() {
    super.initState();
    if (widget.delay == Duration.zero) {
      _started = true;
      _ctrl.forward();
    } else {
      Future<void>.delayed(widget.delay, () {
        if (mounted && !_started) {
          _started = true;
          _ctrl.forward();
        }
      });
    }
  }

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return FadeTransition(
      opacity: _opacity,
      child: SlideTransition(
        position: Tween<Offset>(
          begin: Offset(widget.offsetX / 100, widget.offsetY / 100),
          end: Offset.zero,
        ).animate(CurvedAnimation(parent: _ctrl, curve: Curves.easeOutCubic)),
        child: widget.child,
      ),
    );
  }
}

/// Damped horizontal shake animation triggered whenever [shakeKey] increments.
/// Triggers heavy haptic feedback for unmistakable error feedback.
class FlShake extends StatefulWidget {
  const FlShake({
    super.key,
    required this.shakeKey,
    required this.child,
    this.distance = 10,
    this.duration = const Duration(milliseconds: 420),
    this.haptic = true,
  });

  final int shakeKey;
  final Widget child;
  final double distance;
  final Duration duration;
  final bool haptic;

  @override
  State<FlShake> createState() => _FlShakeState();
}

class _FlShakeState extends State<FlShake> with SingleTickerProviderStateMixin {
  late final AnimationController _ctrl = AnimationController(
    vsync: this,
    duration: widget.duration,
  );

  @override
  void didUpdateWidget(covariant FlShake oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.shakeKey != oldWidget.shakeKey && widget.shakeKey > 0) {
      if (widget.haptic) {
        HapticFeedback.heavyImpact();
      }
      _ctrl.forward(from: 0);
    }
  }

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: _ctrl,
      builder: (context, child) {
        final t = _ctrl.value;
        // 3 damped oscillations returning cleanly to 0
        final dx = math.sin(t * math.pi * 6) * (1 - t) * widget.distance;
        return Transform.translate(offset: Offset(dx, 0), child: child);
      },
      child: widget.child,
    );
  }
}
