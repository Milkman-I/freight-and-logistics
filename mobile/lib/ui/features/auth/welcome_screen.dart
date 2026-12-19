import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:flutter_svg/flutter_svg.dart';
import 'package:go_router/go_router.dart';

import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/fl_widgets.dart';

class WelcomeScreen extends StatelessWidget {
  const WelcomeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final fl = context.fl;

    return LayoutBuilder(
      builder: (context, constraints) {
        final isLandscapeSplit =
            constraints.maxWidth >= 900 &&
            constraints.maxWidth > constraints.maxHeight;

        if (isLandscapeSplit) {
          return _buildSplitLayout(context, fl);
        }

        final isTabletPortrait = constraints.maxWidth >= 560;
        return _buildVerticalLayout(context, fl, isTabletPortrait);
      },
    );
  }

  /// Landscape tablet & desktop: full-bleed 50/50 split banking hero.
  Widget _buildSplitLayout(BuildContext context, FlPalette fl) {
    return Scaffold(
      body: Row(
        children: [
          // Left: full-height emerald brand panel
          Expanded(
            flex: 5,
            child: Stack(
              fit: StackFit.expand,
              children: [
                const DecoratedBox(
                  decoration: BoxDecoration(
                    gradient: LinearGradient(
                      begin: Alignment.topLeft,
                      end: Alignment.bottomRight,
                      colors: [Color(0xFF163300), Color(0xFF234B07)],
                    ),
                  ),
                ),
                Image.asset(
                  'assets/images/emerald_moonrise.png',
                  fit: BoxFit.cover,
                  cacheWidth: 900,
                  filterQuality: FilterQuality.low,
                  opacity: const AlwaysStoppedAnimation(0.22),
                ),
                SafeArea(
                  child: Padding(
                    padding: const EdgeInsets.all(40),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        _buildLightLogo(fl),
                        const Spacer(),
                        Center(
                          child: SizedBox(
                            height: 150,
                            child: SvgPicture.asset(
                              'assets/svg/connected_world.svg',
                              fit: BoxFit.contain,
                              semanticsLabel: 'Connected global banking rails',
                            ),
                          ),
                        ),
                        const SizedBox(height: 28),
                        _buildHeroText(fl, large: true),
                        const Spacer(),
                        _buildTrustLine(light: true, fl: fl),
                      ],
                    ),
                  ),
                ),
              ],
            ),
          ),
          // Right: clean interactive action panel
          Expanded(
            flex: 5,
            child: SafeArea(
              child: Center(
                child: SingleChildScrollView(
                  padding: const EdgeInsets.all(40),
                  child: ConstrainedBox(
                    constraints: const BoxConstraints(maxWidth: 440),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Align(
                          alignment: Alignment.centerRight,
                          child: _buildLocalePill(fl),
                        ),
                        const SizedBox(height: 28),
                        _buildPreviewCard(fl),
                        const SizedBox(height: 16),
                        _buildHighlights(),
                        const SizedBox(height: 28),
                        _buildCtas(context, fl, sideBySide: false),
                      ],
                    ),
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  /// Phone & portrait tablet: full-bleed emerald top header + body + anchored CTAs.
  Widget _buildVerticalLayout(
    BuildContext context,
    FlPalette fl,
    bool isTabletPortrait,
  ) {
    final horizontalPad = isTabletPortrait ? 36.0 : 20.0;
    final contentMaxWidth = isTabletPortrait ? 640.0 : 480.0;

    return Scaffold(
      body: Column(
        children: [
          // Top full-bleed emerald header (always anchored at top)
          Container(
            width: double.infinity,
            decoration: const BoxDecoration(
              gradient: LinearGradient(
                begin: Alignment.topLeft,
                end: Alignment.bottomRight,
                colors: [Color(0xFF163300), Color(0xFF234B07)],
              ),
              borderRadius: BorderRadius.vertical(bottom: Radius.circular(32)),
            ),
            child: ClipRRect(
              borderRadius: const BorderRadius.vertical(
                bottom: Radius.circular(32),
              ),
              child: Stack(
                children: [
                  Positioned.fill(
                    child: Image.asset(
                      'assets/images/emerald_moonrise.png',
                      fit: BoxFit.cover,
                      cacheWidth: 900,
                      filterQuality: FilterQuality.low,
                      opacity: const AlwaysStoppedAnimation(0.22),
                    ),
                  ),
                  SafeArea(
                    bottom: false,
                    child: Center(
                      child: ConstrainedBox(
                        constraints: BoxConstraints(maxWidth: contentMaxWidth),
                        child: Padding(
                          padding: EdgeInsets.fromLTRB(
                            horizontalPad,
                            isTabletPortrait ? 24 : 14,
                            horizontalPad,
                            isTabletPortrait ? 38 : 24,
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                children: [
                                  _buildLightLogo(fl),
                                  const Spacer(),
                                  _buildLocalePill(fl, light: true),
                                ],
                              ),
                              SizedBox(height: isTabletPortrait ? 32 : 18),
                              Row(
                                crossAxisAlignment: CrossAxisAlignment.center,
                                children: [
                                  Expanded(
                                    child: _buildHeroText(
                                      fl,
                                      large: isTabletPortrait,
                                    ),
                                  ),
                                  SizedBox(width: isTabletPortrait ? 24 : 12),
                                  SizedBox(
                                    height: isTabletPortrait ? 116 : 66,
                                    width: isTabletPortrait ? 132 : 76,
                                    child: SvgPicture.asset(
                                      'assets/svg/connected_world.svg',
                                      fit: BoxFit.contain,
                                      semanticsLabel:
                                          'Connected global banking rails',
                                    ),
                                  ),
                                ],
                              ),
                            ],
                          ),
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),

          // Scrollable middle cards
          Expanded(
            child: SingleChildScrollView(
              padding: EdgeInsets.fromLTRB(
                horizontalPad,
                isTabletPortrait ? 32 : 18,
                horizontalPad,
                16,
              ),
              child: Center(
                child: ConstrainedBox(
                  constraints: BoxConstraints(maxWidth: contentMaxWidth),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      _buildPreviewCard(fl),
                      SizedBox(height: isTabletPortrait ? 20 : 12),
                      _buildHighlights(),
                    ],
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
      bottomNavigationBar: SafeArea(
        minimum: EdgeInsets.fromLTRB(
          horizontalPad,
          8,
          horizontalPad,
          isTabletPortrait ? 28 : 16,
        ),
        child: Center(
          heightFactor: 1,
          child: ConstrainedBox(
            constraints: BoxConstraints(maxWidth: contentMaxWidth),
            child: _buildCtas(context, fl, sideBySide: isTabletPortrait),
          ),
        ),
      ),
    );
  }

  Widget _buildLightLogo(FlPalette fl) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.center,
      children: [
        Text.rich(
          TextSpan(
            children: [
              const TextSpan(
                text: 'F',
                style: TextStyle(color: Colors.white),
              ),
              TextSpan(
                text: '&',
                style: TextStyle(color: fl.lime),
              ),
              const TextSpan(
                text: 'L',
                style: TextStyle(color: Colors.white),
              ),
            ],
          ),
          style: const TextStyle(
            fontSize: 26,
            fontWeight: FontWeight.w900,
            letterSpacing: -1.0,
            height: 1.0,
          ),
        ),
        const SizedBox(width: 4),
        Container(
          width: 9,
          height: 9,
          margin: const EdgeInsets.only(top: 8),
          decoration: BoxDecoration(color: fl.lime, shape: BoxShape.circle),
        ),
      ],
    );
  }

  Widget _buildLocalePill(FlPalette fl, {bool light = false}) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
      decoration: BoxDecoration(
        color: light ? Colors.white.withValues(alpha: 0.14) : fl.fog,
        borderRadius: BorderRadius.circular(999),
        border: Border.all(
          color: light ? Colors.white.withValues(alpha: 0.24) : fl.line,
        ),
      ),
      child: Text(
        'EN · Global',
        style: TextStyle(
          fontSize: 12,
          fontWeight: FontWeight.w600,
          color: light ? Colors.white : fl.ink,
        ),
      ),
    );
  }

  Widget _buildHeroText(FlPalette fl, {bool large = false}) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
          decoration: BoxDecoration(
            color: fl.lime,
            borderRadius: BorderRadius.circular(999),
          ),
          child: Text(
            'GLOBAL TREASURY',
            style: TextStyle(
              fontSize: 10,
              fontWeight: FontWeight.w800,
              letterSpacing: 0.7,
              color: fl.onLime,
            ),
          ),
        ),
        SizedBox(height: large ? 16 : 12),
        Text(
          'Global bank accounts\nfor freight & trade',
          style: TextStyle(
            fontSize: large ? 36 : 25,
            fontWeight: FontWeight.w800,
            height: 1.08,
            letterSpacing: large ? -1.2 : -0.8,
            color: Colors.white,
          ),
        ),
        SizedBox(height: large ? 14 : 8),
        Text(
          'Receive USD, EUR & GBP like a local. Auto-settle in stablecoins and pay suppliers across 11 rails.',
          style: TextStyle(
            fontSize: large ? 15 : 13,
            height: 1.45,
            color: const Color(0xFFD5E6C5),
          ),
        ),
      ],
    );
  }

  Widget _buildPreviewCard(FlPalette fl) {
    return FlSlideFadeIn(
      delay: const Duration(milliseconds: 100),
      offsetY: 16,
      child: FlCard(
        padding: const EdgeInsets.all(20),
        borderRadius: 20,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const CurrencyFlagSvg(currency: 'USD', size: 40),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'USD · ACH & Wire',
                        style: TextStyle(
                          fontSize: 15,
                          fontWeight: FontWeight.w800,
                          color: fl.ink,
                        ),
                      ),
                      Text(
                        'Named Business Account',
                        style: TextStyle(fontSize: 12, color: fl.muted),
                      ),
                    ],
                  ),
                ),
                const StatusBadge(status: 'active'),
              ],
            ),
            const SizedBox(height: 18),
            const Row(
              children: [
                Expanded(
                  child: _MiniDetail(label: 'Routing', value: '101019644'),
                ),
                Expanded(
                  child: _MiniDetail(
                    label: 'Account',
                    value: '•••• 4821',
                  ),
                ),
                Expanded(
                  child: _MiniDetail(label: 'Settles to', value: 'USDT'),
                ),
              ],
            ),
            const SizedBox(height: 16),
            Divider(color: fl.line, height: 1),
            const SizedBox(height: 14),
            const Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                _RailChip('USD', currency: 'USD'),
                _RailChip('EUR', currency: 'EUR'),
                _RailChip('GBP', currency: 'GBP'),
                _RailChip('AED', currency: 'AED'),
                _RailChip('SWIFT', rail: 'swift'),
                _RailChip('ACH', rail: 'ach'),
                _RailChip('SEPA', rail: 'sepa'),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildHighlights() {
    return const Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Expanded(
          child: _HighlightTile(
            icon: Icons.bolt_rounded,
            title: 'Instant FX',
            subtitle: 'Live quotes & low fees',
          ),
        ),
        SizedBox(width: 12),
        Expanded(
          child: _HighlightTile(
            icon: Icons.verified_user_outlined,
            title: 'KYB Verified',
            subtitle: 'In-app compliance',
          ),
        ),
      ],
    );
  }

  Widget _buildCtas(
    BuildContext context,
    FlPalette fl, {
    required bool sideBySide,
  }) {
    final getStarted = FlPillButton(
      label: 'Get Started',
      trailingIcon: Icons.arrow_forward_rounded,
      height: 54,
      expand: true,
      onPressed: () {
        HapticFeedback.selectionClick();
        context.push('/auth?mode=signup');
      },
    );
    final signIn = FlPillButton(
      label: 'Sign In',
      primary: false,
      height: 54,
      expand: true,
      onPressed: () {
        HapticFeedback.selectionClick();
        context.push('/auth?mode=signin');
      },
    );

    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (sideBySide)
          Row(
            children: [
              Expanded(child: signIn),
              const SizedBox(width: 14),
              Expanded(child: getStarted),
            ],
          )
        else ...[
          getStarted,
          const SizedBox(height: 12),
          signIn,
        ],
        const SizedBox(height: 14),
        _buildTrustLine(fl: fl),
      ],
    );
  }

  Widget _buildTrustLine({required FlPalette fl, bool light = false}) {
    final color = light ? const Color(0xFFB7D49E) : fl.muted;
    return Row(
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        Icon(Icons.lock_outline_rounded, size: 13, color: color),
        const SizedBox(width: 6),
        Flexible(
          child: Text(
            'Bank-grade encryption • 11 global rails',
            style: TextStyle(
              fontSize: 12,
              color: color,
              fontWeight: FontWeight.w500,
            ),
          ),
        ),
      ],
    );
  }
}

class _MiniDetail extends StatelessWidget {
  const _MiniDetail({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    final fl = context.fl;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: TextStyle(fontSize: 11, color: fl.muted)),
        const SizedBox(height: 2),
        Text(
          value,
          style: TextStyle(
            fontSize: 13,
            fontWeight: FontWeight.w700,
            color: fl.ink,
            fontFeatures: const [FontFeature.tabularFigures()],
          ),
        ),
      ],
    );
  }
}

class _RailChip extends StatelessWidget {
  const _RailChip(this.label, {this.currency, this.rail});

  final String label;
  final String? currency;
  final String? rail;

  @override
  Widget build(BuildContext context) {
    final fl = context.fl;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
      decoration: BoxDecoration(
        color: fl.fog,
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: fl.line),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (currency != null) ...[
            CurrencyFlagSvg(currency: currency!, size: 14),
            const SizedBox(width: 4),
          ] else if (rail != null) ...[
            RailIconSvg(railOrSchema: rail!, size: 14),
            const SizedBox(width: 4),
          ],
          Text(
            label,
            style: TextStyle(
              fontSize: 11,
              fontWeight: FontWeight.w600,
              color: fl.ink,
            ),
          ),
        ],
      ),
    );
  }
}

class _HighlightTile extends StatelessWidget {
  const _HighlightTile({
    required this.icon,
    required this.title,
    required this.subtitle,
  });

  final IconData icon;
  final String title;
  final String subtitle;

  @override
  Widget build(BuildContext context) {
    final fl = context.fl;
    return FlCard(
      padding: const EdgeInsets.all(14),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            width: 34,
            height: 34,
            decoration: BoxDecoration(color: fl.spring, shape: BoxShape.circle),
            child: Icon(icon, size: 18, color: fl.moss),
          ),
          const SizedBox(height: 10),
          Text(
            title,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.w700,
              color: fl.ink,
            ),
          ),
          const SizedBox(height: 2),
          Text(
            subtitle,
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
            style: TextStyle(fontSize: 11.5, color: fl.muted),
          ),
        ],
      ),
    );
  }
}
