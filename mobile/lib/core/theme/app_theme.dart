import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';

import 'app_tokens.dart';

class AppTheme {
  AppTheme._();

  static ThemeData light() => _build(FlPalette.light, Brightness.light);

  static ThemeData dark() => _build(FlPalette.dark, Brightness.dark);

  static ThemeData _build(FlPalette palette, Brightness brightness) {
    final base = brightness == Brightness.light
        ? ThemeData.light(useMaterial3: true)
        : ThemeData.dark(useMaterial3: true);
    final baseText = base.textTheme.apply(
      fontFamily: GoogleFonts.inter().fontFamily,
      bodyColor: palette.ink,
      displayColor: palette.ink,
    );

    final colorScheme = ColorScheme(
      brightness: brightness,
      primary: palette.lime,
      onPrimary: palette.onLime,
      secondary: palette.ink,
      onSecondary: palette.paper,
      error: palette.danger,
      onError: Colors.white,
      surface: palette.paper,
      onSurface: palette.ink,
      surfaceContainerHighest: palette.fog,
      outline: palette.line,
    );

    return ThemeData(
      useMaterial3: true,
      brightness: brightness,
      colorScheme: colorScheme,
      scaffoldBackgroundColor: palette.paper,
      textTheme: baseText,
      extensions: [palette],
      appBarTheme: AppBarTheme(
        backgroundColor: palette.paper,
        foregroundColor: palette.ink,
        elevation: 0,
        scrolledUnderElevation: 0,
        centerTitle: false,
        titleTextStyle: baseText.titleLarge?.copyWith(
          fontWeight: FontWeight.w700,
          color: palette.ink,
          letterSpacing: -0.3,
        ),
      ),
      dividerTheme: DividerThemeData(
        color: palette.line,
        thickness: 1,
        space: 1,
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: palette.fog,
        contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
        hintStyle: TextStyle(color: palette.muted, fontSize: 14),
        labelStyle: TextStyle(color: palette.muted, fontSize: 14),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide(color: palette.line),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide(color: palette.line),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide(color: palette.moss, width: 1.5),
        ),
        errorBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide(color: palette.danger),
        ),
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: palette.paper,
        indicatorColor: palette.spring,
        labelTextStyle: WidgetStateProperty.resolveWith((states) {
          final selected = states.contains(WidgetState.selected);
          return TextStyle(
            fontSize: 12,
            fontWeight: selected ? FontWeight.w700 : FontWeight.w500,
            color: selected ? palette.ink : palette.muted,
          );
        }),
        iconTheme: WidgetStateProperty.resolveWith((states) {
          final selected = states.contains(WidgetState.selected);
          return IconThemeData(
            color: selected ? palette.ink : palette.muted,
            size: 22,
          );
        }),
      ),
    );
  }
}
