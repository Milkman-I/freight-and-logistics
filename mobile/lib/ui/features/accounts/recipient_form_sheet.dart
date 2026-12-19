import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../../banks/bank_rail.dart';
import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/fl_widgets.dart';
import '../../state/app_state.dart';

class RecipientFormSheet extends StatefulWidget {
  const RecipientFormSheet({super.key});

  @override
  State<RecipientFormSheet> createState() => _RecipientFormSheetState();
}

class _RecipientFormSheetState extends State<RecipientFormSheet> {
  BankRailDefinition _rail = BankRailRegistry.all.first;
  String _accountType = 'business';
  final _nameCtrl = TextEditingController();
  final _routingCtrl = TextEditingController();
  final _accountCtrl = TextEditingController();
  final _ibanCtrl = TextEditingController();
  final _swiftCtrl = TextEditingController();
  String _currency = 'USD';

  final _addrLineCtrl = TextEditingController();
  final _cityCtrl = TextEditingController();
  final _countryCtrl = TextEditingController(text: 'US');
  final _postalCtrl = TextEditingController();

  String _institutionCountry = 'NG';
  List<Map<String, String>> _institutions = const [];
  bool _loadingInstitutions = false;
  bool _submitting = false;
  String? _error;

  @override
  void dispose() {
    _nameCtrl.dispose();
    _routingCtrl.dispose();
    _accountCtrl.dispose();
    _ibanCtrl.dispose();
    _swiftCtrl.dispose();
    _addrLineCtrl.dispose();
    _cityCtrl.dispose();
    _countryCtrl.dispose();
    _postalCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadInstitutions() async {
    if (!_rail.requiresInstitutionLookup) return;
    setState(() => _loadingInstitutions = true);
    try {
      final list = await context.read<AppState>().api.getMetaInstitutions(
        _institutionCountry,
        _rail.schema,
      );
      if (mounted) {
        setState(() {
          _institutions = list;
          if (list.isNotEmpty) {
            _routingCtrl.text = list.first['value'] ?? '';
          }
        });
      }
    } catch (_) {
    } finally {
      if (mounted) setState(() => _loadingInstitutions = false);
    }
  }

  Future<void> _submit() async {
    final name = _nameCtrl.text.trim();
    if (name.isEmpty) {
      setState(() => _error = 'Recipient name is required.');
      return;
    }

    setState(() {
      _submitting = true;
      _error = null;
    });

    try {
      final details = _rail.buildDetails(
        displayName: name,
        accountType: _accountType,
        routing: _routingCtrl.text.trim(),
        account: _accountCtrl.text.trim(),
        iban: _ibanCtrl.text.trim(),
        swiftCode: _swiftCtrl.text.trim(),
        currency: _currency,
        beneficiaryAddress: _rail.needsBeneficiaryAddress
            ? {
                'line1': _addrLineCtrl.text.trim(),
                'city': _cityCtrl.text.trim(),
                'country': _countryCtrl.text.trim().toUpperCase(),
                'postalCode': _postalCtrl.text.trim(),
              }
            : const {},
      );
      final state = context.read<AppState>();
      await state.api.createRecipient(name: name, details: details);
      await state.refreshDashboard(sync: true);
      if (mounted) Navigator.pop(context);
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final fl = context.fl;

    return DraggableScrollableSheet(
      initialChildSize: 0.85,
      minChildSize: 0.5,
      maxChildSize: 0.95,
      expand: false,
      builder: (context, scrollCtrl) => ListView(
        controller: scrollCtrl,
        padding: EdgeInsets.fromLTRB(
          20,
          20,
          20,
          20 + MediaQuery.of(context).viewInsets.bottom,
        ),
        children: [
          Text(
            'Add Recipient',
            style: TextStyle(
              fontSize: 20,
              fontWeight: FontWeight.w800,
              color: fl.ink,
            ),
          ),
          const SizedBox(height: 14),
          if (_error != null) ...[
            FlCard(
              backgroundColor: fl.danger.withValues(alpha: 0.1),
              padding: const EdgeInsets.all(12),
              child: Text(_error!, style: TextStyle(color: fl.danger)),
            ),
            const SizedBox(height: 12),
          ],
          DropdownButtonFormField<BankRailDefinition>(
            initialValue: _rail,
            decoration: const InputDecoration(labelText: 'Bank Rail'),
            items: BankRailRegistry.all
                .map(
                  (b) => DropdownMenuItem(
                    value: b,
                    child: Row(
                      children: [
                        RailIconSvg(railOrSchema: b.schema, size: 20),
                        const SizedBox(width: 8),
                        Flexible(
                          child: Text(b.title, overflow: TextOverflow.ellipsis),
                        ),
                      ],
                    ),
                  ),
                )
                .toList(),
            onChanged: (v) {
              if (v == null) return;
              setState(() {
                _rail = v;
                _currency = v.currencies.first;
                _institutionCountry =
                    v.defaultInstitutionCountry ??
                    (v.institutionCountryOptions.isNotEmpty
                        ? v.institutionCountryOptions.first
                        : 'NG');
                _institutions = const [];
                _routingCtrl.clear();
              });
              _loadInstitutions();
            },
          ),
          const SizedBox(height: 12),
          SegmentedButton<String>(
            segments: const [
              ButtonSegment(value: 'business', label: Text('Business')),
              ButtonSegment(value: 'individual', label: Text('Individual')),
            ],
            selected: {_accountType},
            onSelectionChanged: (s) => setState(() => _accountType = s.first),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _nameCtrl,
            decoration: const InputDecoration(
              labelText: 'Beneficiary / Account Name',
            ),
          ),
          if (_rail.requiresInstitutionLookup) ...[
            const SizedBox(height: 12),
            DropdownButtonFormField<String>(
              key: ValueKey(
                'inst_country_${_rail.schema}_$_institutionCountry',
              ),
              initialValue:
                  _rail.institutionCountryOptions.contains(_institutionCountry)
                  ? _institutionCountry
                  : _rail.institutionCountryOptions.firstOrNull,
              decoration: const InputDecoration(labelText: 'Country'),
              items: _rail.institutionCountryOptions
                  .map(
                    (c) => DropdownMenuItem(
                      value: c,
                      child: Row(
                        children: [
                          CountryFlagSvg(code: c, size: 18),
                          const SizedBox(width: 8),
                          Text(c),
                        ],
                      ),
                    ),
                  )
                  .toList(),
              onChanged: (v) {
                if (v == null) return;
                setState(() {
                  _institutionCountry = v;
                  _institutions = const [];
                  _routingCtrl.clear();
                });
                _loadInstitutions();
              },
            ),
            const SizedBox(height: 12),
            if (_loadingInstitutions)
              const LinearProgressIndicator()
            else if (_institutions.isNotEmpty)
              DropdownButtonFormField<String>(
                key: ValueKey(
                  'inst_${_rail.schema}_${_institutionCountry}_${_institutions.length}',
                ),
                initialValue:
                    _institutions.any((i) => i['value'] == _routingCtrl.text)
                    ? _routingCtrl.text
                    : _institutions.first['value'],
                decoration: const InputDecoration(labelText: 'Bank / Provider'),
                items: _institutions
                    .map(
                      (i) => DropdownMenuItem(
                        value: i['value'],
                        child: Text(i['label'] ?? i['value'] ?? ''),
                      ),
                    )
                    .toList(),
                onChanged: (v) => _routingCtrl.text = v ?? '',
              ),
          ],
          for (final field in _rail.recipientFields) ...[
            const SizedBox(height: 12),
            if (field.options != null)
              DropdownButtonFormField<String>(
                key: ValueKey('field_${_rail.schema}_${field.key}_$_currency'),
                initialValue: field.options!.contains(_currency)
                    ? _currency
                    : field.options!.first,
                decoration: InputDecoration(labelText: field.label),
                items: field.options!
                    .map((o) => DropdownMenuItem(value: o, child: Text(o)))
                    .toList(),
                onChanged: (v) => setState(() => _currency = v ?? _currency),
              )
            else
              TextField(
                controller: switch (field.key) {
                  RecipientFieldKey.routing => _routingCtrl,
                  RecipientFieldKey.account => _accountCtrl,
                  RecipientFieldKey.iban => _ibanCtrl,
                  RecipientFieldKey.swiftCode => _swiftCtrl,
                  RecipientFieldKey.currency => _routingCtrl,
                },
                decoration: InputDecoration(
                  labelText: field.label,
                  hintText: field.placeholder,
                ),
              ),
          ],
          if (_rail.needsBeneficiaryAddress) ...[
            const SizedBox(height: 14),
            Text(
              'Beneficiary Address',
              style: TextStyle(fontWeight: FontWeight.w700, color: fl.ink),
            ),
            const SizedBox(height: 8),
            TextField(
              controller: _addrLineCtrl,
              decoration: const InputDecoration(labelText: 'Street Address'),
            ),
            const SizedBox(height: 10),
            Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _cityCtrl,
                    decoration: const InputDecoration(labelText: 'City'),
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: TextField(
                    controller: _postalCtrl,
                    decoration: const InputDecoration(labelText: 'Postal Code'),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 10),
            TextField(
              controller: _countryCtrl,
              decoration: const InputDecoration(
                labelText: 'Country Code (e.g. US)',
              ),
            ),
          ],
          const SizedBox(height: 20),
          FlPillButton(
            label: 'Save Recipient',
            loading: _submitting,
            expand: true,
            onPressed: _submit,
          ),
        ],
      ),
    );
  }
}
