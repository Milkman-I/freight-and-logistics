import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/fl_widgets.dart';

class WelcomeScreen extends StatelessWidget {
  const WelcomeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final fl = context.fl;

    return Scaffold(
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 440),
            child: LayoutBuilder(
              builder: (context, constraints) {
                return SingleChildScrollView(
                  padding: const EdgeInsets.fromLTRB(24, 16, 24, 24),
                  child: ConstrainedBox(
                    constraints: BoxConstraints(
                      minHeight: constraints.maxHeight - 40,
                    ),
                    child: IntrinsicHeight(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          // Top Bar
                          Row(
                            children: [
                              const FlLogo(size: 26),
                              const Spacer(),
                              Container(
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 12,
                                  vertical: 6,
                                ),
                                decoration: BoxDecoration(
                                  color: fl.fog,
                                  borderRadius: BorderRadius.circular(999),
                                  border: Border.all(color: fl.line),
                                ),
                                child: Text(
                                  'EN · Global',
                                  style: TextStyle(
                                    fontSize: 12,
                                    fontWeight: FontWeight.w600,
                                    color: fl.ink,
                                  ),
                                ),
                              ),
                            ],
                          ),
                          const SizedBox(height: 28),

                          // Eyebrow pill
                          Align(
                            alignment: Alignment.centerLeft,
                            child: Container(
                              padding: const EdgeInsets.symmetric(
                                horizontal: 10,
                                vertical: 5,
                              ),
                              decoration: BoxDecoration(
                                color: fl.spring,
                                borderRadius: BorderRadius.circular(999),
                              ),
                              child: Text(
                                'TREASURY FOR FREIGHT & TRADE',
                                style: TextStyle(
                                  fontSize: 10,
                                  fontWeight: FontWeight.w800,
                                  letterSpacing: 0.7,
                                  color: fl.ink,
                                ),
                              ),
                            ),
                          ),
                          const SizedBox(height: 12),

                          // Editorial Hero
                          Text(
                            'Global bank accounts for freight & trade',
                            style: TextStyle(
                              fontSize: 32,
                              fontWeight: FontWeight.w800,
                              height: 1.08,
                              letterSpacing: -1.0,
                              color: fl.ink,
                            ),
                          ),
                          const SizedBox(height: 10),
                          Text(
                            'Receive USD, EUR & GBP like a local. Auto-settle in stablecoins and pay suppliers across 11 global rails.',
                            style: TextStyle(
                              fontSize: 14,
                              height: 1.5,
                              color: fl.muted,
                            ),
                          ),
                          const SizedBox(height: 22),

                          // Live Virtual Account Preview Card
                          Container(
                            padding: const EdgeInsets.all(18),
                            decoration: BoxDecoration(
                              color: fl.fog,
                              borderRadius: BorderRadius.circular(20),
                              border: Border.all(color: fl.line),
                            ),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Row(
                                  children: [
                                    _CurrencyBadge(
                                      symbol: '\$',
                                      bg: fl.lime,
                                      fg: fl.onLime,
                                    ),
                                    const SizedBox(width: 10),
                                    Expanded(
                                      child: Column(
                                        crossAxisAlignment:
                                            CrossAxisAlignment.start,
                                        children: [
                                          Text(
                                            'USD · ACH & Wire',
                                            style: TextStyle(
                                              fontSize: 14,
                                              fontWeight: FontWeight.w800,
                                              color: fl.ink,
                                            ),
                                          ),
                                          Text(
                                            'Named Business Account',
                                            style: TextStyle(
                                              fontSize: 12,
                                              color: fl.muted,
                                            ),
                                          ),
                                        ],
                                      ),
                                    ),
                                    const StatusBadge(status: 'active'),
                                  ],
                                ),
                                const SizedBox(height: 16),
                                Row(
                                  children: [
                                    Expanded(
                                      child: _MiniDetail(
                                        label: 'Routing',
                                        value: '101019644',
                                      ),
                                    ),
                                    Expanded(
                                      child: _MiniDetail(
                                        label: 'Account',
                                        value: '•••• 4821',
                                      ),
                                    ),
                                    Expanded(
                                      child: _MiniDetail(
                                        label: 'Settles to',
                                        value: 'USDT',
                                      ),
                                    ),
                                  ],
                                ),
                                const SizedBox(height: 14),
                                Divider(color: fl.line, height: 1),
                                const SizedBox(height: 12),
                                Row(
                                  children: [
                                    _RailChip('USD'),
                                    const SizedBox(width: 6),
                                    _RailChip('EUR'),
                                    const SizedBox(width: 6),
                                    _RailChip('GBP'),
                                    const SizedBox(width: 6),
                                    _RailChip('AED'),
                                    const SizedBox(width: 6),
                                    _RailChip('+7 rails'),
                                  ],
                                ),
                              ],
                            ),
                          ),
                          const SizedBox(height: 12),

                          // 2-Column Highlight Cards
                          Row(
                            children: [
                              Expanded(
                                child: _HighlightTile(
                                  icon: Icons.bolt_rounded,
                                  title: 'Instant FX',
                                  subtitle: 'Live quotes & low fees',
                                ),
                              ),
                              const SizedBox(width: 12),
                              Expanded(
                                child: _HighlightTile(
                                  icon: Icons.verified_user_outlined,
                                  title: 'KYB Verified',
                                  subtitle: 'In-app RFI & compliance',
                                ),
                              ),
                            ],
                          ),

                          const Spacer(),
                          const SizedBox(height: 22),

                          // Sticky Bottom CTAs
                          SizedBox(
                            height: 54,
                            child: FilledButton(
                              onPressed: () =>
                                  context.push('/auth?mode=signup'),
                              style: FilledButton.styleFrom(
                                backgroundColor: fl.lime,
                                foregroundColor: fl.onLime,
                                elevation: 0,
                                shape: const StadiumBorder(),
                              ),
                              child: Text(
                                'Get Started',
                                style: TextStyle(
                                  color: fl.onLime,
                                  fontSize: 15,
                                  fontWeight: FontWeight.w700,
                                ),
                              ),
                            ),
                          ),
                          const SizedBox(height: 10),
                          SizedBox(
                            height: 52,
                            child: OutlinedButton(
                              onPressed: () =>
                                  context.push('/auth?mode=signin'),
                              style: OutlinedButton.styleFrom(
                                backgroundColor: fl.paper,
                                foregroundColor: fl.ink,
                                side: BorderSide(color: fl.line),
                                shape: const StadiumBorder(),
                              ),
                              child: Text(
                                'Sign In',
                                style: TextStyle(
                                  color: fl.ink,
                                  fontSize: 15,
                                  fontWeight: FontWeight.w700,
                                ),
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                );
              },
            ),
          ),
        ),
      ),
    );
  }
}

class _CurrencyBadge extends StatelessWidget {
  const _CurrencyBadge({
    required this.symbol,
    required this.bg,
    required this.fg,
  });

  final String symbol;
  final Color bg;
  final Color fg;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 38,
      height: 38,
      decoration: BoxDecoration(color: bg, shape: BoxShape.circle),
      alignment: Alignment.center,
      child: Text(
        symbol,
        style: TextStyle(
          color: fg,
          fontSize: 17,
          fontWeight: FontWeight.w800,
        ),
      ),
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
  const _RailChip(this.label);

  final String label;

  @override
  Widget build(BuildContext context) {
    final fl = context.fl;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
      decoration: BoxDecoration(
        color: fl.paper,
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: fl.line),
      ),
      child: Text(
        label,
        style: TextStyle(
          fontSize: 11,
          fontWeight: FontWeight.w600,
          color: fl.ink,
        ),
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
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: fl.fog,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: fl.line),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: 20, color: fl.moss),
          const SizedBox(height: 8),
          Text(
            title,
            style: TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.w700,
              color: fl.ink,
            ),
          ),
          const SizedBox(height: 2),
          Text(
            subtitle,
            style: TextStyle(fontSize: 11, color: fl.muted),
          ),
        ],
      ),
    );
  }
}
