import 'package:flutter/foundation.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

class AuthRepository extends ChangeNotifier {
  AuthRepository([this._client]) {
    _client?.auth.onAuthStateChange.listen((_) {
      notifyListeners();
    });
  }

  final SupabaseClient? _client;

  Session? get currentSession => _client?.auth.currentSession;
  User? get currentUser => _client?.auth.currentUser;
  bool get isSignedIn => currentSession != null;

  Future<String?> getAccessToken() async => currentSession?.accessToken;

  Future<void> signInWithPassword({required String email, required String password}) async {
    final client = _client;
    if (client == null) {
      throw StateError(
        'Supabase is not configured. Pass --dart-define=SUPABASE_PUBLISHABLE_KEY=...',
      );
    }
    await client.auth.signInWithPassword(email: email.trim(), password: password);
    notifyListeners();
  }

  Future<AuthResponse> signUp({
    required String email,
    required String password,
    required String fullName,
  }) async {
    final client = _client;
    if (client == null) {
      throw StateError(
        'Supabase is not configured. Pass --dart-define=SUPABASE_PUBLISHABLE_KEY=...',
      );
    }
    final res = await client.auth.signUp(
      email: email.trim(),
      password: password,
      data: {'full_name': fullName.trim()},
    );
    notifyListeners();
    return res;
  }

  Future<void> signOut() async {
    await _client?.auth.signOut();
    notifyListeners();
  }
}
