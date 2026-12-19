import 'package:material_ui/material_ui.dart';
import 'package:flutter_svg/flutter_svg.dart';

/// Maps an ISO-2 country code (or EU) to a bundled circular flag SVG.
class CountryFlagSvg extends StatelessWidget {
  const CountryFlagSvg({super.key, required this.code, this.size = 24});

  final String code;
  final double size;

  static String assetForCountry(String raw) {
    final c = raw.trim().toUpperCase();
    return switch (c) {
      'US' || 'PR' => 'assets/svg/flags/us.svg',
      'EU' ||
      'DE' ||
      'FR' ||
      'ES' ||
      'IT' ||
      'NL' ||
      'BE' ||
      'AT' ||
      'IE' ||
      'PT' ||
      'FI' ||
      'GR' ||
      'LU' ||
      'EE' ||
      'LV' ||
      'LT' ||
      'SK' ||
      'SI' ||
      'CY' ||
      'MT' ||
      'HR' => 'assets/svg/flags/eu.svg',
      'GB' || 'UK' => 'assets/svg/flags/gb.svg',
      'AE' => 'assets/svg/flags/ae.svg',
      'AU' => 'assets/svg/flags/au.svg',
      'CH' => 'assets/svg/flags/ch.svg',
      'MX' => 'assets/svg/flags/mx.svg',
      'BR' => 'assets/svg/flags/br.svg',
      'CO' => 'assets/svg/flags/co.svg',
      'NG' => 'assets/svg/flags/ng.svg',
      _ => 'assets/svg/flags/global.svg',
    };
  }

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: size,
      height: size,
      child: SvgPicture.asset(
        assetForCountry(code),
        width: size,
        height: size,
        fit: BoxFit.contain,
        semanticsLabel: '$code flag',
      ),
    );
  }
}

/// Maps a fiat or stablecoin currency code to a bundled circular SVG icon.
class CurrencyFlagSvg extends StatelessWidget {
  const CurrencyFlagSvg({super.key, required this.currency, this.size = 28});

  final String currency;
  final double size;

  static String assetForCurrency(String raw) {
    final c = raw.trim().toUpperCase();
    return switch (c) {
      'USD' => 'assets/svg/flags/us.svg',
      'EUR' => 'assets/svg/flags/eu.svg',
      'GBP' => 'assets/svg/flags/gb.svg',
      'AED' => 'assets/svg/flags/ae.svg',
      'AUD' => 'assets/svg/flags/au.svg',
      'CHF' => 'assets/svg/flags/ch.svg',
      'MXN' => 'assets/svg/flags/mx.svg',
      'BRL' => 'assets/svg/flags/br.svg',
      'COP' => 'assets/svg/flags/co.svg',
      'NGN' => 'assets/svg/flags/ng.svg',
      'USDT' || 'USDC' || 'EURC' || 'BRLA' => 'assets/svg/rails/crypto.svg',
      _ => 'assets/svg/flags/global.svg',
    };
  }

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: size,
      height: size,
      child: SvgPicture.asset(
        assetForCurrency(currency),
        width: size,
        height: size,
        fit: BoxFit.contain,
        semanticsLabel: '$currency icon',
      ),
    );
  }
}

/// Maps a bank schema or payment rail name (e.g. `bank_us`, `ach`, `swift`,
/// `sepa`, `faster_payments`, `pix`, `spei`, `bnb`, `base-sepolia`) to a
/// bundled vector icon SVG.
class RailIconSvg extends StatelessWidget {
  const RailIconSvg({super.key, required this.railOrSchema, this.size = 28});

  final String railOrSchema;
  final double size;

  static String assetForRail(String raw) {
    final r = raw.trim().toLowerCase();
    if (r.contains('swift')) return 'assets/svg/rails/swift.svg';
    if (r.contains('sepa')) return 'assets/svg/rails/sepa.svg';
    if (r.contains('ach') || r == 'bank_us') return 'assets/svg/rails/ach.svg';
    if (r.contains('wire')) return 'assets/svg/rails/wire.svg';
    if (r.contains('faster') || r.contains('fps') || r == 'bank_uk') {
      return 'assets/svg/rails/fps.svg';
    }
    if (r.contains('pix') || r == 'bank_br_pix') {
      return 'assets/svg/rails/pix.svg';
    }
    if (r.contains('spei') || r == 'bank_mexico') {
      return 'assets/svg/rails/spei.svg';
    }
    if (r.contains('evm') ||
        r.contains('bnb') ||
        r.contains('bsc') ||
        r.contains('base') ||
        r.contains('starknet') ||
        r.contains('polygon') ||
        r.contains('arbitrum')) {
      return 'assets/svg/rails/crypto.svg';
    }
    return 'assets/svg/rails/wire.svg';
  }

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: size,
      height: size,
      child: SvgPicture.asset(
        assetForRail(railOrSchema),
        width: size,
        height: size,
        fit: BoxFit.contain,
        semanticsLabel: '$railOrSchema rail icon',
      ),
    );
  }
}
