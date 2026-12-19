import 'package:material_ui/material_ui.dart';
import 'package:flutter_svg/flutter_svg.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/fl_widgets.dart';
import '../../../data/models/onboarding_models.dart';
import '../../state/app_state.dart';

class OnboardingScreen extends StatefulWidget {
  const OnboardingScreen({super.key});

  @override
  State<OnboardingScreen> createState() => _OnboardingScreenState();
}

class _OnboardingScreenState extends State<OnboardingScreen> {
  final _nameCtrl = TextEditingController();
  String _accountType = 'business';
  String? _country;
  String? _category;

  List<MetaCountry> _countries = const [];
  List<MetaCategory> _categories = const [];
  bool _loadingMeta = true;
  bool _submitting = false;
  int _shakeKey = 0;
  String? _error;

  void _triggerError(String message) {
    setState(() {
      _error = message;
      _shakeKey++;
    });
  }

  @override
  void initState() {
    super.initState();
    _loadMeta();
  }

  @override
  void dispose() {
    _nameCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadMeta() async {
    setState(() {
      _loadingMeta = true;
      _error = null;
    });
    try {
      final api = context.read<AppState>().api;
      final res = await Future.wait([
        api.getCountries(),
        api.getCategories(_accountType),
      ]);
      if (!mounted) return;
      setState(() {
        _countries = res[0] as List<MetaCountry>;
        _categories = res[1] as List<MetaCategory>;
        _country ??= _countries.isNotEmpty ? _countries.first.code : null;
        _category = _categories.isNotEmpty ? _categories.first.code : null;
      });
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _loadingMeta = false);
    }
  }

  Future<void> _switchType(String type) async {
    if (_accountType == type) return;
    setState(() => _accountType = type);
    await _loadMeta();
  }

  Future<void> _submit() async {
    if (_nameCtrl.text.trim().isEmpty ||
        _country == null ||
        _category == null) {
      _triggerError('Please complete all fields.');
      return;
    }

    setState(() {
      _submitting = true;
      _error = null;
    });

    try {
      final state = context.read<AppState>();
      final res = await state.api.createOnboardingAccount(
        type: _accountType,
        name: _nameCtrl.text.trim(),
        country: _country!,
        category: _category!,
      );
      final targetUrl = res.tosUrl ?? res.kycUrl;
      if (targetUrl != null && targetUrl.isNotEmpty) {
        await launchUrl(
          Uri.parse(targetUrl),
          mode: LaunchMode.inAppBrowserView,
        );
      }
      await state.bootstrap(sync: true);
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final fl = context.fl;

    return Scaffold(
      appBar: AppBar(
        title: const Text('Account Setup'),
        actions: [
          TextButton(
            onPressed: () => context.read<AppState>().signOut(),
            child: Text('Sign out', style: TextStyle(color: fl.muted)),
          ),
        ],
      ),
      body: SafeArea(
        child: _loadingMeta
            ? const Center(child: CircularProgressIndicator())
            : Center(
                child: SingleChildScrollView(
                  padding: const EdgeInsets.all(20),
                  child: ConstrainedBox(
                    constraints: const BoxConstraints(maxWidth: 520),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Center(
                          child: SizedBox(
                            height: 120,
                            child: SvgPicture.asset(
                              'assets/svg/security_on.svg',
                              fit: BoxFit.contain,
                              semanticsLabel: 'Verified onboarding security',
                            ),
                          ),
                        ),
                        const SizedBox(height: 16),
                        Text(
                          'Set up your global account',
                          style: TextStyle(
                            fontSize: 24,
                            fontWeight: FontWeight.w800,
                            color: fl.ink,
                          ),
                        ),
                        const SizedBox(height: 6),
                        Text(
                          'Tell us about your entity to unlock virtual bank rails and KYC.',
                          style: TextStyle(fontSize: 14, color: fl.muted),
                        ),
                        const SizedBox(height: 20),
                        if (_error != null) ...[
                          FlShake(
                            shakeKey: _shakeKey,
                            child: FlCard(
                              backgroundColor: fl.danger.withValues(alpha: 0.1),
                              padding: const EdgeInsets.all(12),
                              child: Row(
                                children: [
                                  Icon(
                                    Icons.error_outline_rounded,
                                    color: fl.danger,
                                    size: 18,
                                  ),
                                  const SizedBox(width: 8),
                                  Expanded(
                                    child: Text(
                                      _error!,
                                      style: TextStyle(
                                        color: fl.danger,
                                        fontSize: 13,
                                      ),
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ),
                          const SizedBox(height: 16),
                        ],
                        SegmentedButton<String>(
                          segments: const [
                            ButtonSegment(
                              value: 'business',
                              label: Text('Business'),
                              icon: Icon(Icons.business_rounded),
                            ),
                            ButtonSegment(
                              value: 'individual',
                              label: Text('Individual'),
                              icon: Icon(Icons.person_rounded),
                            ),
                          ],
                          selected: {_accountType},
                          onSelectionChanged: (s) => _switchType(s.first),
                        ),
                        const SizedBox(height: 18),
                        TextField(
                          controller: _nameCtrl,
                          decoration: InputDecoration(
                            labelText: _accountType == 'business'
                                ? 'Registered Business Name'
                                : 'Full Legal Name',
                          ),
                        ),
                        const SizedBox(height: 14),
                        DropdownButtonFormField<String>(
                          key: ValueKey(
                            'country_${_countries.length}_$_country',
                          ),
                          initialValue: _country,
                          decoration: const InputDecoration(
                            labelText: 'Country',
                          ),
                          items: _countries
                              .map(
                                (c) => DropdownMenuItem(
                                  value: c.code,
                                  child: Row(
                                    children: [
                                      CountryFlagSvg(code: c.code, size: 18),
                                      const SizedBox(width: 8),
                                      Flexible(
                                        child: Text(
                                          c.name,
                                          overflow: TextOverflow.ellipsis,
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                              )
                              .toList(),
                          onChanged: (v) => setState(() => _country = v),
                        ),
                        const SizedBox(height: 14),
                        DropdownButtonFormField<String>(
                          key: ValueKey(
                            'cat_${_accountType}_${_categories.length}_$_category',
                          ),
                          initialValue: _category,
                          decoration: const InputDecoration(
                            labelText: 'Category',
                          ),
                          items: _categories
                              .map(
                                (c) => DropdownMenuItem(
                                  value: c.code,
                                  child: Text(c.name),
                                ),
                              )
                              .toList(),
                          onChanged: (v) => setState(() => _category = v),
                        ),
                        const SizedBox(height: 24),
                        FlPillButton(
                          label: 'Continue to Verification',
                          loading: _submitting,
                          expand: true,
                          onPressed: _submit,
                        ),
                      ],
                    ),
                  ),
                ),
              ),
      ),
    );
  }
}
