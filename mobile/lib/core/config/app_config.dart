/// Runtime configuration for F&L Mobile.
///
/// Override at build/run time using `--dart-define`:
/// - `API_BASE_URL` (defaults to production `https://api.freight-logistics.xyz`)
/// - `SUPABASE_URL`
/// - `SUPABASE_ANON_KEY`
class AppConfig {
  AppConfig._();

  static const String apiBaseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'https://api.freight-logistics.xyz',
  );

  static const String supabaseUrl = String.fromEnvironment(
    'SUPABASE_URL',
    defaultValue: 'https://uruyalkqyuiosbasufpu.supabase.co',
  );

  static const String supabaseAnonKey = String.fromEnvironment(
    'SUPABASE_ANON_KEY',
    defaultValue: '',
  );

  static bool get hasSupabaseConfig =>
      supabaseUrl.isNotEmpty && supabaseAnonKey.isNotEmpty;
}
