import 'package:material_ui/material_ui.dart';
import 'package:google_fonts/google_fonts.dart';

import '../theme/fl_colors.dart';

class FlLogo extends StatelessWidget {
  const FlLogo({super.key, this.fontSize = 24, this.light = false});

  final double fontSize;
  final bool light;

  @override
  Widget build(BuildContext context) {
    final c = FlColors.of(context);
    final letterColor = light ? const Color(0xFFE9F5DF) : c.ink;

    return Row(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.center,
      children: [
        Text.rich(
          TextSpan(
            style: GoogleFonts.inter(
              fontSize: fontSize,
              fontWeight: FontWeight.w900,
              letterSpacing: -0.8,
              height: 1,
            ),
            children: [
              TextSpan(
                text: 'F',
                style: TextStyle(color: letterColor),
              ),
              TextSpan(
                text: '&',
                style: TextStyle(color: c.lime),
              ),
              TextSpan(
                text: 'L',
                style: TextStyle(color: letterColor),
              ),
            ],
          ),
        ),
        SizedBox(width: fontSize * 0.25),
        Container(
          width: fontSize * 0.36,
          height: fontSize * 0.36,
          decoration: BoxDecoration(color: c.lime, shape: BoxShape.circle),
        ),
      ],
    );
  }
}
