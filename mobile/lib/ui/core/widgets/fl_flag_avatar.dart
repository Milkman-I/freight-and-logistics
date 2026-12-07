import 'package:fandl_mobile/ui/core/theme/fl_colors.dart';
import 'package:flutter_svg/flutter_svg.dart';
import 'package:material_ui/material_ui.dart';

class FlFlagAvatar extends StatelessWidget {
  const FlFlagAvatar({super.key, required this.code, this.size = 32});

  final String code;
  final double size;

  static const _currencyToFlag = {
    'USD': 'us',
    'USDC': 'us',
    'US': 'us',
    'EUR': 'eu',
    'EURC': 'eu',
    'EU': 'eu',
    'GBP': 'gb',
    'GB': 'gb',
    'AED': 'ae',
    'AE': 'ae',
    'AUD': 'au',
    'AU': 'au',
    'BRL': 'br',
    'BR': 'br',
    'CAD': 'ca',
    'CA': 'ca',
    'CHF': 'ch',
    'CH': 'ch',
    'COP': 'co',
    'CO': 'co',
    'INR': 'in',
    'IN': 'in',
    'JPY': 'jp',
    'JP': 'jp',
    'MXN': 'mx',
    'MX': 'mx',
    'NGN': 'ng',
    'NG': 'ng',
    'SGD': 'sg',
    'SG': 'sg',
    'TRY': 'tr',
    'TR': 'tr',
    'ZAR': 'za',
    'ZA': 'za',
  };

  @override
  Widget build(BuildContext context) {
    final c = FlColors.of(context);
    final normalized = code.trim().toUpperCase();
    final flag = _currencyToFlag[normalized];

    if (flag == null) {
      return Container(
        width: size,
        height: size,
        decoration: BoxDecoration(
          color: c.spring,
          shape: BoxShape.circle,
          border: Border.all(color: c.line),
        ),
        alignment: Alignment.center,
        child: Text(
          normalized.length >= 2 ? normalized.substring(0, 2) : normalized,
          style: TextStyle(fontSize: size * 0.34, fontWeight: FontWeight.w800, color: c.ink),
        ),
      );
    }

    return Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        border: Border.all(color: c.line),
      ),
      clipBehavior: Clip.antiAlias,
      child: SvgPicture.asset(
        'assets/flags/$flag.svg',
        width: size,
        height: size,
        fit: BoxFit.cover,
      ),
    );
  }
}
