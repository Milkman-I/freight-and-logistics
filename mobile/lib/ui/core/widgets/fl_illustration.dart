import 'package:flutter_svg/flutter_svg.dart';
import 'package:material_ui/material_ui.dart';

class FlIllustration extends StatelessWidget {
  const FlIllustration({super.key, required this.name, this.height = 120});

  final String name;
  final double height;

  @override
  Widget build(BuildContext context) {
    return SvgPicture.asset('assets/illustrations/$name.svg', height: height, fit: BoxFit.contain);
  }
}
