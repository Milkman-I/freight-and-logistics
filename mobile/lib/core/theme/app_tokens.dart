import 'package:material_ui/material_ui.dart';

/// F&L — Lime Voltage Design Tokens.
/// Mirrors `frontend/src/tokens.css` for Light & Dark themes.
@immutable
class FlPalette extends ThemeExtension<FlPalette> {
  const FlPalette({
    required this.ink,
    required this.lime,
    required this.onLime,
    required this.moss,
    required this.spring,
    required this.paper,
    required this.fog,
    required this.line,
    required this.muted,
    required this.success,
    required this.warning,
    required this.danger,
    required this.info,
  });

  final Color ink;
  final Color lime;
  final Color onLime;
  final Color moss;
  final Color spring;
  final Color paper;
  final Color fog;
  final Color line;
  final Color muted;
  final Color success;
  final Color warning;
  final Color danger;
  final Color info;

  static const light = FlPalette(
    ink: Color(0xFF163300),
    lime: Color(0xFF9FE870),
    onLime: Color(0xFF163300),
    moss: Color(0xFF5B8A1E),
    spring: Color(0xFFE9F5DF),
    paper: Color(0xFFFDFDFC),
    fog: Color(0xFFF3F5F0),
    line: Color(0xFFE6EAE4),
    muted: Color(0xFF45553B),
    success: Color(0xFF3D8A15),
    warning: Color(0xFFF5A623),
    danger: Color(0xFFE5484D),
    info: Color(0xFF0052FF),
  );

  static const dark = FlPalette(
    ink: Color(0xFFE9F5DF),
    lime: Color(0xFF9FE870),
    onLime: Color(0xFF163300),
    moss: Color(0xFF5B8A1E),
    spring: Color(0xFF2A4012),
    paper: Color(0xFF12260A),
    fog: Color(0xFF1A2E0E),
    line: Color(0xFF33461F),
    muted: Color(0xFFA9BCA0),
    success: Color(0xFF6DD13A),
    warning: Color(0xFFF5A623),
    danger: Color(0xFFFF6B6B),
    info: Color(0xFF5C94FF),
  );

  @override
  FlPalette copyWith({
    Color? ink,
    Color? lime,
    Color? onLime,
    Color? moss,
    Color? spring,
    Color? paper,
    Color? fog,
    Color? line,
    Color? muted,
    Color? success,
    Color? warning,
    Color? danger,
    Color? info,
  }) {
    return FlPalette(
      ink: ink ?? this.ink,
      lime: lime ?? this.lime,
      onLime: onLime ?? this.onLime,
      moss: moss ?? this.moss,
      spring: spring ?? this.spring,
      paper: paper ?? this.paper,
      fog: fog ?? this.fog,
      line: line ?? this.line,
      muted: muted ?? this.muted,
      success: success ?? this.success,
      warning: warning ?? this.warning,
      danger: danger ?? this.danger,
      info: info ?? this.info,
    );
  }

  @override
  FlPalette lerp(ThemeExtension<FlPalette>? other, double t) {
    if (other is! FlPalette) return this;
    return FlPalette(
      ink: Color.lerp(ink, other.ink, t)!,
      lime: Color.lerp(lime, other.lime, t)!,
      onLime: Color.lerp(onLime, other.onLime, t)!,
      moss: Color.lerp(moss, other.moss, t)!,
      spring: Color.lerp(spring, other.spring, t)!,
      paper: Color.lerp(paper, other.paper, t)!,
      fog: Color.lerp(fog, other.fog, t)!,
      line: Color.lerp(line, other.line, t)!,
      muted: Color.lerp(muted, other.muted, t)!,
      success: Color.lerp(success, other.success, t)!,
      warning: Color.lerp(warning, other.warning, t)!,
      danger: Color.lerp(danger, other.danger, t)!,
      info: Color.lerp(info, other.info, t)!,
    );
  }
}

extension FlThemeContext on BuildContext {
  FlPalette get fl => Theme.of(this).extension<FlPalette>() ?? FlPalette.light;
}
