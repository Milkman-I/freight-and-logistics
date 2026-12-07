import 'dart:ui';

import 'package:fandl_mobile/ui/core/theme/fl_theme.dart';
import 'package:fandl_mobile/ui/core/widgets/fl_flag_avatar.dart';
import 'package:fandl_mobile/ui/core/widgets/fl_illustration.dart';
import 'package:fandl_mobile/ui/core/widgets/fl_logo.dart';
import 'package:flutter/services.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

class WelcomeView extends StatefulWidget {
  const WelcomeView({super.key});

  @override
  State<WelcomeView> createState() => _WelcomeViewState();
}

class _WelcomeViewState extends State<WelcomeView> {
  final _pageController = PageController();
  int _currentPage = 0;

  @override
  void dispose() {
    _pageController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFF163300),
      body: Container(
        width: double.infinity,
        decoration: const BoxDecoration(
          color: Color(0xFF163300),
          image: DecorationImage(
            image: AssetImage('assets/images/emerald_moonrise.png'),
            fit: BoxFit.cover,
            opacity: 0.2,
          ),
        ),
        child: Container(
          decoration: const BoxDecoration(
            gradient: RadialGradient(
              center: Alignment(0, -0.35),
              radius: 0.95,
              colors: [Color(0x229FE870), Color(0xEC163300)],
            ),
          ),
          child: SafeArea(
            child: Center(
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 520),
                child: Column(
                  children: [
                    // Top Bar
                    Padding(
                      padding: const EdgeInsets.fromLTRB(22, 16, 18, 8),
                      child: Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          const FlLogo(fontSize: 24, light: true),
                          TextButton(
                            onPressed: () => context.go('/login'),
                            style: TextButton.styleFrom(
                              foregroundColor: const Color(0xFFE9F5DF),
                              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                            ),
                            child: const Text(
                              'Sign in',
                              style: TextStyle(fontSize: 13, fontWeight: FontWeight.w700),
                            ),
                          ),
                        ],
                      ),
                    ),

                    // 3-Slide Interactive Showcase
                    Expanded(
                      child: ScrollConfiguration(
                        behavior: const _MouseDragScrollBehavior(),
                        child: PageView(
                          controller: _pageController,
                          onPageChanged: (idx) => setState(() => _currentPage = idx),
                          children: const [
                            _WelcomeSlide(
                              eyebrow: 'COLLECT GLOBALLY',
                              headline: 'GLOBAL PAYMENT\nINFRASTRUCTURE.',
                              subtitle: 'Open named USD checking and European IBAN accounts. Collect on ACH, Wire & SEPA.',
                              visual: _CollectVisual(),
                            ),
                            _WelcomeSlide(
                              eyebrow: 'HOLD & CONVERT',
                              headline: 'SETTLE ON BASE.\n0% MARKUP.',
                              subtitle: 'Lock live FX rates between USD, EUR, USDC, and EURC with transparent upfront fees.',
                              visual: _ConvertVisual(),
                            ),
                            _WelcomeSlide(
                              eyebrow: 'PAY OUT WORLDWIDE',
                              headline: 'MOVE MONEY\nWITHOUT BORDERS.',
                              subtitle: 'Send carrier, supplier, and global contractor payouts with idempotent settlement tracking.',
                              visual: _PayoutVisual(),
                            ),
                          ],
                        ),
                      ),
                    ),

                    // Slide Indicators & Desktop/Web Stepper Controls
                    Row(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        IconButton(
                          onPressed: _currentPage > 0
                              ? () {
                                  HapticFeedback.selectionClick();
                                  _pageController.previousPage(
                                    duration: const Duration(milliseconds: 280),
                                    curve: Curves.easeOutCubic,
                                  );
                                }
                              : null,
                          tooltip: 'Previous slide',
                          icon: Icon(
                            Icons.chevron_left_rounded,
                            color: _currentPage > 0
                                ? const Color(0xFFE9F5DF)
                                : const Color(0xFF33461F),
                          ),
                        ),
                        const SizedBox(width: 8),
                        for (var i = 0; i < 3; i++)
                          GestureDetector(
                            onTap: () {
                              HapticFeedback.selectionClick();
                              _pageController.animateToPage(
                                i,
                                duration: const Duration(milliseconds: 280),
                                curve: Curves.easeOutCubic,
                              );
                            },
                            child: AnimatedContainer(
                              duration: const Duration(milliseconds: 220),
                              margin: const EdgeInsets.symmetric(horizontal: 4),
                              height: 6,
                              width: _currentPage == i ? 24 : 6,
                              decoration: BoxDecoration(
                                color: _currentPage == i
                                    ? const Color(0xFF9FE870)
                                    : const Color(0xFF33461F),
                                borderRadius: BorderRadius.circular(999),
                              ),
                            ),
                          ),
                        const SizedBox(width: 8),
                        IconButton(
                          onPressed: _currentPage < 2
                              ? () {
                                  HapticFeedback.selectionClick();
                                  _pageController.nextPage(
                                    duration: const Duration(milliseconds: 280),
                                    curve: Curves.easeOutCubic,
                                  );
                                }
                              : null,
                          tooltip: 'Next slide',
                          icon: Icon(
                            Icons.chevron_right_rounded,
                            color: _currentPage < 2
                                ? const Color(0xFFE9F5DF)
                                : const Color(0xFF33461F),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 22),

                    // Bottom CTA Dock
                    Padding(
                      padding: const EdgeInsets.fromLTRB(22, 0, 22, 24),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          SizedBox(
                            height: 54,
                            child: FilledButton(
                              onPressed: () => context.go('/signup'),
                              style: FilledButton.styleFrom(
                                backgroundColor: const Color(0xFF9FE870),
                                foregroundColor: const Color(0xFF163300),
                              ),
                              child: const Row(
                                mainAxisAlignment: MainAxisAlignment.center,
                                children: [
                                  Text(
                                    'OPEN YOUR ACCOUNT',
                                    style: TextStyle(
                                      fontSize: 13,
                                      fontWeight: FontWeight.w900,
                                      letterSpacing: 0.8,
                                    ),
                                  ),
                                  SizedBox(width: 8),
                                  Icon(Icons.arrow_forward_rounded, size: 18),
                                ],
                              ),
                            ),
                          ),
                          const SizedBox(height: 10),
                          SizedBox(
                            height: 50,
                            child: OutlinedButton(
                              onPressed: () => context.go('/login'),
                              style: OutlinedButton.styleFrom(
                                foregroundColor: const Color(0xFFE9F5DF),
                                side: const BorderSide(color: Color(0xFF33461F), width: 1.5),
                              ),
                              child: const Text(
                                'SIGN IN',
                                style: TextStyle(
                                  fontSize: 13,
                                  fontWeight: FontWeight.w800,
                                  letterSpacing: 0.8,
                                ),
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _WelcomeSlide extends StatelessWidget {
  const _WelcomeSlide({
    required this.eyebrow,
    required this.headline,
    required this.subtitle,
    required this.visual,
  });

  final String eyebrow;
  final String headline;
  final String subtitle;
  final Widget visual;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: SingleChildScrollView(
        padding: const EdgeInsets.symmetric(horizontal: 22, vertical: 12),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            visual,
            const SizedBox(height: 20),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 5),
              decoration: BoxDecoration(
                color: const Color(0xFF2A4012),
                borderRadius: BorderRadius.circular(999),
              ),
              child: Text(
                eyebrow,
                style: const TextStyle(
                  fontSize: 10,
                  fontWeight: FontWeight.w800,
                  letterSpacing: 1.3,
                  color: Color(0xFF9FE870),
                ),
              ),
            ),
            const SizedBox(height: 14),
            Text(
              headline,
              textAlign: TextAlign.center,
              style: const TextStyle(
                fontSize: 30,
                fontWeight: FontWeight.w900,
                height: 1.02,
                letterSpacing: -1.0,
                color: Color(0xFFF4FAEB),
              ),
            ),
            const SizedBox(height: 12),
            Text(
              subtitle,
              textAlign: TextAlign.center,
              style: const TextStyle(fontSize: 14, height: 1.45, color: Color(0xFFC9E3AE)),
            ),
          ],
        ),
      ),
    );
  }
}

class _CollectVisual extends StatelessWidget {
  const _CollectVisual();

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Container(
          width: double.infinity,
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
          decoration: BoxDecoration(
            color: const Color(0xFFF4FAEB),
            borderRadius: BorderRadius.circular(22),
            border: Border.all(color: const Color(0x339FE870)),
          ),
          child: const FlIllustration(name: 'transfer_money', height: 108),
        ),
        const SizedBox(height: 10),
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
          decoration: BoxDecoration(
            color: const Color(0xFFFDFDFC).withValues(alpha: 0.96),
            borderRadius: BorderRadius.circular(20),
          ),
          child: Row(
            children: [
              const FlFlagAvatar(code: 'US', size: 32),
              const SizedBox(width: 12),
              const Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'USD Checking',
                      style: TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.w800,
                        color: Color(0xFF163300),
                      ),
                    ),
                    Text('ACH · Fedwire', style: TextStyle(fontSize: 11, color: Color(0xFF45553B))),
                  ],
                ),
              ),
              Text('021000021', style: FlTheme.mono(fontSize: 12, color: const Color(0xFF5B8A1E))),
            ],
          ),
        ),
        const SizedBox(height: 10),
        Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            color: const Color(0xFFE9F5DF),
            borderRadius: BorderRadius.circular(22),
          ),
          child: Row(
            children: [
              const FlFlagAvatar(code: 'EU', size: 32),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      'EUR Named IBAN',
                      style: TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.w800,
                        color: Color(0xFF163300),
                      ),
                    ),
                    Text(
                      'DE89 •••• •••• 0130',
                      style: FlTheme.mono(
                        fontSize: 13,
                        fontWeight: FontWeight.w800,
                        color: const Color(0xFF163300),
                      ),
                    ),
                  ],
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 3),
                decoration: BoxDecoration(
                  color: const Color(0xFF163300),
                  borderRadius: BorderRadius.circular(999),
                ),
                child: const Text(
                  'Active',
                  style: TextStyle(
                    fontSize: 10,
                    fontWeight: FontWeight.w700,
                    color: Color(0xFF9FE870),
                  ),
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }
}

class _ConvertVisual extends StatelessWidget {
  const _ConvertVisual();

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Container(
          width: double.infinity,
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
          decoration: BoxDecoration(
            color: const Color(0xFFF4FAEB),
            borderRadius: BorderRadius.circular(22),
            border: Border.all(color: const Color(0x339FE870)),
          ),
          child: const FlIllustration(name: 'wallet', height: 100),
        ),
        const SizedBox(height: 10),
        Container(
          padding: const EdgeInsets.all(18),
          decoration: BoxDecoration(
            color: const Color(0xFF12260A),
            borderRadius: BorderRadius.circular(24),
            border: Border.all(color: const Color(0xFF33461F)),
          ),
          child: Column(
            children: [
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  const Row(
                    children: [
                      FlFlagAvatar(code: 'US', size: 22),
                      SizedBox(width: 8),
                      Text(
                        'USD CHECKING',
                        style: TextStyle(
                          fontSize: 11,
                          fontWeight: FontWeight.w800,
                          color: Color(0xFFA9BCA0),
                        ),
                      ),
                    ],
                  ),
                  Text(
                    r'$10,000.00',
                    style: FlTheme.mono(
                      fontSize: 18,
                      fontWeight: FontWeight.w800,
                      color: const Color(0xFFF4FAEB),
                    ),
                  ),
                ],
              ),
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 10),
                child: Row(
                  children: [
                    Expanded(child: Divider(color: Color(0xFF33461F))),
                    Padding(
                      padding: EdgeInsets.symmetric(horizontal: 10),
                      child: CircleAvatar(
                        radius: 14,
                        backgroundColor: Color(0xFF9FE870),
                        child: Icon(Icons.swap_vert_rounded, size: 16, color: Color(0xFF163300)),
                      ),
                    ),
                    Expanded(child: Divider(color: Color(0xFF33461F))),
                  ],
                ),
              ),
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  const Row(
                    children: [
                      FlFlagAvatar(code: 'EU', size: 22),
                      SizedBox(width: 8),
                      Text(
                        'BASE EURC',
                        style: TextStyle(
                          fontSize: 11,
                          fontWeight: FontWeight.w800,
                          color: Color(0xFF9FE870),
                        ),
                      ),
                    ],
                  ),
                  Text(
                    '€9,214.00',
                    style: FlTheme.mono(
                      fontSize: 18,
                      fontWeight: FontWeight.w800,
                      color: const Color(0xFF9FE870),
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
      ],
    );
  }
}

class _PayoutVisual extends StatelessWidget {
  const _PayoutVisual();

  @override
  Widget build(BuildContext context) {
    const rails = [
      ('US · ACH', 'Same day'),
      ('EU · SEPA', 'Instant'),
      ('Base · 0x', '< 5 sec'),
      ('Fedwire', 'Wire rail'),
    ];
    return Column(
      children: [
        Container(
          width: double.infinity,
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
          decoration: BoxDecoration(
            color: const Color(0xFFF4FAEB),
            borderRadius: BorderRadius.circular(22),
            border: Border.all(color: const Color(0x339FE870)),
          ),
          child: const FlIllustration(name: 'security', height: 100),
        ),
        const SizedBox(height: 10),
        for (var i = 0; i < rails.length; i += 2) ...[
          Row(
            children: [
              Expanded(
                child: _RailTile(title: rails[i].$1, subtitle: rails[i].$2),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _RailTile(title: rails[i + 1].$1, subtitle: rails[i + 1].$2),
              ),
            ],
          ),
          if (i == 0) const SizedBox(height: 10),
        ],
      ],
    );
  }
}

class _RailTile extends StatelessWidget {
  const _RailTile({required this.title, required this.subtitle});

  final String title;
  final String subtitle;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: const Color(0xFF12260A),
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: const Color(0xFF33461F)),
      ),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  title,
                  style: const TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w800,
                    color: Color(0xFFF4FAEB),
                  ),
                ),
                Text(subtitle, style: const TextStyle(fontSize: 10, color: Color(0xFFA9BCA0))),
              ],
            ),
          ),
          const CircleAvatar(
            radius: 10,
            backgroundColor: Color(0xFF9FE870),
            child: Icon(Icons.check_rounded, size: 12, color: Color(0xFF163300)),
          ),
        ],
      ),
    );
  }
}

class _MouseDragScrollBehavior extends MaterialScrollBehavior {
  const _MouseDragScrollBehavior();

  @override
  Set<PointerDeviceKind> get dragDevices => const {
    PointerDeviceKind.touch,
    PointerDeviceKind.mouse,
    PointerDeviceKind.trackpad,
  };
}
