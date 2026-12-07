import 'package:fandl_mobile/ui/core/theme/fl_colors.dart';
import 'package:fandl_mobile/ui/core/theme/fl_theme.dart';
import 'package:fandl_mobile/ui/core/widgets/fl_illustration.dart';
import 'package:fandl_mobile/ui/core/widgets/fl_logo.dart';
import 'package:fandl_mobile/ui/core/widgets/fl_widgets.dart';
import 'package:fandl_mobile/ui/features/auth/view_models/auth_view_model.dart';
import 'package:flutter/services.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

class AuthView extends StatefulWidget {
  const AuthView({super.key, required this.viewModel, required this.isSignup});

  final AuthViewModel viewModel;
  final bool isSignup;

  @override
  State<AuthView> createState() => _AuthViewState();
}

class _AuthViewState extends State<AuthView> {
  final _firstNameCtrl = TextEditingController();
  final _lastNameCtrl = TextEditingController();
  final _emailCtrl = TextEditingController();
  final _passwordCtrl = TextEditingController();

  bool _showPassword = false;
  bool _agreed = false;

  @override
  void dispose() {
    _firstNameCtrl.dispose();
    _lastNameCtrl.dispose();
    _emailCtrl.dispose();
    _passwordCtrl.dispose();
    super.dispose();
  }

  Future<void> _onSubmit() async {
    await widget.viewModel.submit(
      isSignup: widget.isSignup,
      firstName: _firstNameCtrl.text,
      lastName: _lastNameCtrl.text,
      email: _emailCtrl.text,
      password: _passwordCtrl.text,
      agreedToTerms: _agreed,
    );
  }

  @override
  Widget build(BuildContext context) {
    final c = FlColors.of(context);

    return LayoutBuilder(
      builder: (context, constraints) {
        final isSplit = constraints.maxWidth >= 900;
        if (isSplit) {
          return Scaffold(
            backgroundColor: c.paper,
            body: Row(
              children: [
                const Expanded(child: _DesktopBrandPane()),
                Expanded(child: SafeArea(child: _buildDesktopFormPane(context, c))),
              ],
            ),
          );
        }

        return _buildMobileLayout(context, c);
      },
    );
  }

  Widget _buildMobileLayout(BuildContext context, FlColors c) {
    final isSignup = widget.isSignup;

    return Scaffold(
      backgroundColor: const Color(0xFF163300),
      body: Column(
        children: [
          // Pinned Deep-Forest Branded Header (zero top whitespace void)
          Container(
            width: double.infinity,
            decoration: const BoxDecoration(
              color: Color(0xFF163300),
              image: DecorationImage(
                image: AssetImage('assets/images/emerald_moonrise.png'),
                fit: BoxFit.cover,
                opacity: 0.22,
              ),
            ),
            child: Container(
              decoration: const BoxDecoration(
                gradient: LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  colors: [Color(0x99163300), Color(0xF2163300)],
                ),
              ),
              child: SafeArea(
                bottom: false,
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(20, 12, 20, 24),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          IconButton(
                            onPressed: () {
                              HapticFeedback.selectionClick();
                              context.go('/welcome');
                            },
                            tooltip: 'Back',
                            style: IconButton.styleFrom(
                              backgroundColor: const Color(0xFF23470B),
                              side: const BorderSide(color: Color(0xFF33461F)),
                            ),
                            icon: const Icon(
                              Icons.arrow_back_rounded,
                              size: 18,
                              color: Color(0xFFE9F5DF),
                            ),
                          ),
                          const SizedBox(width: 12),
                          const FlLogo(fontSize: 22, light: true),
                        ],
                      ),
                      const SizedBox(height: 22),
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 4),
                        decoration: BoxDecoration(
                          color: const Color(0xFF2A4012),
                          borderRadius: BorderRadius.circular(999),
                        ),
                        child: Text(
                          isSignup ? 'INDIVIDUAL KYC & BUSINESS KYB' : 'MEMBER ACCESS',
                          style: const TextStyle(
                            fontSize: 10,
                            fontWeight: FontWeight.w800,
                            letterSpacing: 1.2,
                            color: Color(0xFF9FE870),
                          ),
                        ),
                      ),
                      const SizedBox(height: 10),
                      Text(
                        isSignup ? 'Open your F&L account' : 'Welcome back',
                        style: const TextStyle(
                          fontSize: 28,
                          fontWeight: FontWeight.w900,
                          letterSpacing: -0.8,
                          height: 1.05,
                          color: Color(0xFFF4FAEB),
                        ),
                      ),
                      const SizedBox(height: 6),
                      Text(
                        isSignup
                            ? 'Collect USD & EUR locally and settle globally on Base.'
                            : 'Sign in to manage virtual accounts, wallets, and payouts.',
                        style: const TextStyle(fontSize: 13, height: 1.4, color: Color(0xFFC9E3AE)),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ),

          // Rising Paper Sheet filling the rest of the screen
          Expanded(
            child: Container(
              width: double.infinity,
              decoration: BoxDecoration(
                color: c.paper,
                borderRadius: const BorderRadius.vertical(top: Radius.circular(30)),
              ),
              child: SafeArea(
                top: false,
                child: SingleChildScrollView(
                  padding: const EdgeInsets.fromLTRB(22, 22, 22, 28),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      _ModeSwitcher(
                        isSignup: isSignup,
                        onSelect: (signup) {
                          HapticFeedback.selectionClick();
                          widget.viewModel.clearMessages();
                          context.go(signup ? '/signup' : '/login');
                        },
                      ),
                      const SizedBox(height: 22),
                      AnimatedSize(
                        duration: const Duration(milliseconds: 220),
                        curve: Curves.easeOutCubic,
                        child: _buildFormFields(context, c),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildDesktopFormPane(BuildContext context, FlColors c) {
    final isSignup = widget.isSignup;
    return Center(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 460),
        child: SingleChildScrollView(
          padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 24),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Row(
                children: [
                  IconButton(
                    onPressed: () => context.go('/welcome'),
                    tooltip: 'Back',
                    style: IconButton.styleFrom(
                      backgroundColor: c.fog,
                      side: BorderSide(color: c.line),
                    ),
                    icon: Icon(Icons.arrow_back_rounded, size: 18, color: c.ink),
                  ),
                  const Spacer(),
                  SizedBox(
                    width: 240,
                    child: _ModeSwitcher(
                      isSignup: isSignup,
                      onSelect: (signup) {
                        widget.viewModel.clearMessages();
                        context.go(signup ? '/signup' : '/login');
                      },
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 28),
              Align(
                alignment: Alignment.centerLeft,
                child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 5),
                  decoration: BoxDecoration(
                    color: c.spring,
                    borderRadius: BorderRadius.circular(999),
                  ),
                  child: Text(
                    isSignup ? 'INDIVIDUAL KYC & BUSINESS KYB' : 'MEMBER ACCESS',
                    style: TextStyle(
                      fontSize: 10,
                      fontWeight: FontWeight.w800,
                      letterSpacing: 1.2,
                      color: c.moss,
                    ),
                  ),
                ),
              ),
              const SizedBox(height: 12),
              Text(
                isSignup ? 'Open your F&L account' : 'Welcome back',
                style: TextStyle(
                  fontSize: 32,
                  fontWeight: FontWeight.w900,
                  letterSpacing: -0.9,
                  height: 1.05,
                  color: c.ink,
                ),
              ),
              const SizedBox(height: 6),
              Text(
                isSignup
                    ? 'Set up credentials for individual verification or freight business treasury.'
                    : 'Sign in to manage virtual accounts, wallets, and global payouts.',
                style: TextStyle(fontSize: 14, height: 1.4, color: c.muted),
              ),
              const SizedBox(height: 22),
              _buildFormFields(context, c),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildFormFields(BuildContext context, FlColors c) {
    final isSignup = widget.isSignup;

    return ListenableBuilder(
      listenable: widget.viewModel,
      builder: (context, _) {
        final vm = widget.viewModel;
        final score = vm.passwordScore(_passwordCtrl.text);

        return AutofillGroup(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              if (vm.error != null) ...[
                FlNoticeBanner(
                  message: vm.error!,
                  kind: FlNoticeKind.error,
                  onDismiss: vm.clearMessages,
                ),
                const SizedBox(height: 16),
              ],
              if (vm.success != null) ...[
                FlNoticeBanner(
                  message: vm.success!,
                  kind: FlNoticeKind.success,
                  onDismiss: vm.clearMessages,
                ),
                const SizedBox(height: 16),
              ],

              if (isSignup) ...[
                Row(
                  children: [
                    Expanded(
                      child: _LabeledField(
                        label: 'First name',
                        controller: _firstNameCtrl,
                        hintText: 'Jane',
                        textInputAction: TextInputAction.next,
                        autofillHints: const [AutofillHints.givenName],
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: _LabeledField(
                        label: 'Last name',
                        controller: _lastNameCtrl,
                        hintText: 'Doe',
                        textInputAction: TextInputAction.next,
                        autofillHints: const [AutofillHints.familyName],
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 14),
              ],

              _LabeledField(
                label: 'Work or personal email',
                controller: _emailCtrl,
                hintText: 'you@company.com',
                keyboardType: TextInputType.emailAddress,
                textInputAction: TextInputAction.next,
                autofillHints: const [AutofillHints.email],
                prefixIcon: Icon(Icons.mail_outline_rounded, size: 18, color: c.muted),
              ),
              const SizedBox(height: 14),

              _LabeledField(
                label: 'Password',
                controller: _passwordCtrl,
                hintText: isSignup ? 'At least 8 characters' : '••••••••',
                obscureText: !_showPassword,
                onChanged: (_) => setState(() {}),
                onSubmitted: (_) => _onSubmit(),
                autofillHints: [isSignup ? AutofillHints.newPassword : AutofillHints.password],
                prefixIcon: Icon(Icons.lock_outline_rounded, size: 18, color: c.muted),
                suffixIcon: IconButton(
                  onPressed: () => setState(() => _showPassword = !_showPassword),
                  icon: Icon(
                    _showPassword ? Icons.visibility_off_outlined : Icons.visibility_outlined,
                    size: 18,
                    color: c.muted,
                  ),
                ),
              ),

              if (isSignup && _passwordCtrl.text.isNotEmpty) ...[
                const SizedBox(height: 10),
                Row(
                  children: [
                    for (var i = 1; i <= 3; i++) ...[
                      Expanded(
                        child: Container(
                          height: 4,
                          decoration: BoxDecoration(
                            borderRadius: BorderRadius.circular(999),
                            color: score >= i
                                ? (score == 3
                                      ? c.moss
                                      : score == 2
                                      ? c.warning
                                      : c.danger)
                                : c.line,
                          ),
                        ),
                      ),
                      if (i < 3) const SizedBox(width: 6),
                    ],
                    const SizedBox(width: 10),
                    Text(
                      score == 3
                          ? 'Strong'
                          : score == 2
                          ? 'Fair'
                          : 'Weak',
                      style: TextStyle(
                        fontSize: 11,
                        fontWeight: FontWeight.w700,
                        color: score == 3
                            ? c.moss
                            : score == 2
                            ? c.warning
                            : c.danger,
                      ),
                    ),
                  ],
                ),
              ],

              if (isSignup) ...[
                const SizedBox(height: 14),
                InkWell(
                  borderRadius: BorderRadius.circular(14),
                  onTap: () => setState(() => _agreed = !_agreed),
                  child: Container(
                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                    decoration: BoxDecoration(
                      color: _agreed ? c.spring.withValues(alpha: 0.65) : c.fog,
                      borderRadius: BorderRadius.circular(14),
                      border: Border.all(color: _agreed ? c.moss.withValues(alpha: 0.4) : c.line),
                    ),
                    child: Row(
                      children: [
                        Container(
                          width: 20,
                          height: 20,
                          decoration: BoxDecoration(
                            color: _agreed ? c.ink : c.paper,
                            borderRadius: BorderRadius.circular(6),
                            border: Border.all(color: _agreed ? c.ink : c.line, width: 1.5),
                          ),
                          child: _agreed
                              ? Icon(Icons.check_rounded, size: 14, color: c.lime)
                              : null,
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: Text(
                            'I agree to the F&L Terms of Service and Privacy Policy.',
                            style: TextStyle(
                              fontSize: 12,
                              fontWeight: FontWeight.w600,
                              color: c.ink,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ],

              const SizedBox(height: 22),
              SizedBox(
                height: 52,
                child: FilledButton(
                  onPressed: vm.isLoading ? null : _onSubmit,
                  child: vm.isLoading
                      ? const SizedBox(
                          width: 18,
                          height: 18,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        )
                      : Row(
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: [
                            Text(isSignup ? 'OPEN ACCOUNT' : 'SIGN IN'),
                            const SizedBox(width: 8),
                            const Icon(Icons.arrow_forward_rounded, size: 17),
                          ],
                        ),
                ),
              ),
              const SizedBox(height: 16),

              Wrap(
                alignment: WrapAlignment.center,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  Text(
                    isSignup ? 'Already have an account?' : 'New to F&L?',
                    style: TextStyle(fontSize: 13, color: c.muted),
                  ),
                  TextButton(
                    onPressed: () {
                      vm.clearMessages();
                      context.go(isSignup ? '/login' : '/signup');
                    },
                    child: Text(
                      isSignup ? 'Sign in' : 'Create account',
                      style: TextStyle(fontSize: 13, fontWeight: FontWeight.w800, color: c.ink),
                    ),
                  ),
                ],
              ),
            ],
          ),
        );
      },
    );
  }
}

class _ModeSwitcher extends StatelessWidget {
  const _ModeSwitcher({required this.isSignup, required this.onSelect});

  final bool isSignup;
  final ValueChanged<bool> onSelect;

  @override
  Widget build(BuildContext context) {
    final c = FlColors.of(context);
    return Container(
      padding: const EdgeInsets.all(4),
      decoration: BoxDecoration(
        color: c.fog,
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: c.line),
      ),
      child: Row(
        children: [
          Expanded(
            child: _ModeTab(label: 'SIGN IN', selected: !isSignup, onTap: () => onSelect(false)),
          ),
          Expanded(
            child: _ModeTab(label: 'OPEN ACCOUNT', selected: isSignup, onTap: () => onSelect(true)),
          ),
        ],
      ),
    );
  }
}

class _ModeTab extends StatelessWidget {
  const _ModeTab({required this.label, required this.selected, required this.onTap});

  final String label;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final c = FlColors.of(context);
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final selectedBg = isDark ? c.lime : c.ink;
    final selectedFg = isDark ? c.onLime : c.lime;
    return GestureDetector(
      onTap: onTap,
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 160),
        padding: const EdgeInsets.symmetric(vertical: 10),
        decoration: BoxDecoration(
          color: selected ? selectedBg : Colors.transparent,
          borderRadius: BorderRadius.circular(999),
        ),
        child: Text(
          label,
          textAlign: TextAlign.center,
          style: TextStyle(
            fontSize: 11,
            fontWeight: FontWeight.w800,
            letterSpacing: 0.6,
            color: selected ? selectedFg : c.muted,
          ),
        ),
      ),
    );
  }
}

class _LabeledField extends StatelessWidget {
  const _LabeledField({
    required this.label,
    required this.controller,
    this.hintText,
    this.obscureText = false,
    this.keyboardType,
    this.textInputAction,
    this.autofillHints,
    this.prefixIcon,
    this.suffixIcon,
    this.onChanged,
    this.onSubmitted,
  });

  final String label;
  final TextEditingController controller;
  final String? hintText;
  final bool obscureText;
  final TextInputType? keyboardType;
  final TextInputAction? textInputAction;
  final Iterable<String>? autofillHints;
  final Widget? prefixIcon;
  final Widget? suffixIcon;
  final ValueChanged<String>? onChanged;
  final ValueChanged<String>? onSubmitted;

  @override
  Widget build(BuildContext context) {
    final c = FlColors.of(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: c.ink),
        ),
        const SizedBox(height: 6),
        TextField(
          controller: controller,
          obscureText: obscureText,
          keyboardType: keyboardType,
          textInputAction: textInputAction,
          autofillHints: autofillHints,
          onChanged: onChanged,
          onSubmitted: onSubmitted,
          decoration: InputDecoration(
            hintText: hintText,
            filled: true,
            fillColor: c.fog.withValues(alpha: 0.7),
            prefixIcon: prefixIcon,
            suffixIcon: suffixIcon,
          ),
        ),
      ],
    );
  }
}

class _DesktopBrandPane extends StatelessWidget {
  const _DesktopBrandPane();

  @override
  Widget build(BuildContext context) {
    const bullets = [
      'US ACH, Fedwire & Named EUR SEPA IBAN',
      'Due MPC Vault or self-custody 0x / Starknet',
      'Transparent FX quotes · 0% F&L markup',
    ];
    const metrics = [('2 min', 'Setup'), ('<60s', 'KYC / KYB'), ('0%', 'FX markup')];

    return Container(
      padding: const EdgeInsets.all(48),
      decoration: const BoxDecoration(
        color: Color(0xFF163300),
        image: DecorationImage(
          image: AssetImage('assets/images/emerald_moonrise.png'),
          fit: BoxFit.cover,
          opacity: 0.24,
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          const FlLogo(fontSize: 28, light: true),
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 14),
                decoration: BoxDecoration(
                  color: const Color(0xFFF4FAEB),
                  borderRadius: BorderRadius.circular(22),
                  border: Border.all(color: const Color(0x339FE870)),
                ),
                child: const FlIllustration(name: 'transfer_money', height: 120),
              ),
              const SizedBox(height: 24),
              const Text(
                'MOVE MONEY\nWITHOUT BORDERS.',
                style: TextStyle(
                  fontSize: 42,
                  fontWeight: FontWeight.w900,
                  height: 0.96,
                  letterSpacing: -1.4,
                  color: Color(0xFFF4FAEB),
                ),
              ),
              const SizedBox(height: 20),
              for (final b in bullets) ...[
                Row(
                  children: [
                    const CircleAvatar(
                      radius: 10,
                      backgroundColor: Color(0xFF9FE870),
                      child: Icon(Icons.check_rounded, size: 13, color: Color(0xFF163300)),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Text(
                        b,
                        style: const TextStyle(
                          fontSize: 14,
                          fontWeight: FontWeight.w600,
                          color: Color(0xFFE9F5DF),
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
              ],
            ],
          ),
          Row(
            children: [
              for (final m in metrics)
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        m.$1,
                        style: FlTheme.mono(
                          fontSize: 26,
                          fontWeight: FontWeight.w800,
                          color: const Color(0xFF9FE870),
                        ),
                      ),
                      Text(m.$2, style: const TextStyle(fontSize: 12, color: Color(0xFFA9BCA0))),
                    ],
                  ),
                ),
            ],
          ),
        ],
      ),
    );
  }
}
