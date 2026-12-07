import 'package:flutter/foundation.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

import 'package:fandl_mobile/data/repositories/auth_repository.dart';

class AuthViewModel extends ChangeNotifier {
  AuthViewModel({required AuthRepository authRepository}) : _auth = authRepository;

  final AuthRepository _auth;

  bool _isLoading = false;
  bool get isLoading => _isLoading;

  String? _error;
  String? get error => _error;

  String? _success;
  String? get success => _success;

  void clearMessages() {
    _error = null;
    _success = null;
    notifyListeners();
  }

  int passwordScore(String password) {
    if (password.isEmpty) return 0;
    final hasUpper = RegExp(r'[A-Z]').hasMatch(password);
    final hasDigit = RegExp(r'[0-9]').hasMatch(password);
    if (password.length >= 12 && hasUpper && hasDigit) return 3;
    if (password.length >= 8) return 2;
    return 1;
  }

  Future<bool> submit({
    required bool isSignup,
    required String firstName,
    required String lastName,
    required String email,
    required String password,
    required bool agreedToTerms,
  }) async {
    _error = null;
    _success = null;

    if (!RegExp(r'^\S+@\S+\.\S+$').hasMatch(email.trim())) {
      _error = 'That email does not look right — check and try again.';
      notifyListeners();
      return false;
    }

    if (isSignup) {
      if (!agreedToTerms) {
        _error = 'Please agree to the Terms of Service & Privacy Policy to continue.';
        notifyListeners();
        return false;
      }
      if (password.length < 8) {
        _error = 'Password must be at least 8 characters.';
        notifyListeners();
        return false;
      }
    } else if (password.isEmpty) {
      _error = 'Please enter your password.';
      notifyListeners();
      return false;
    }

    _isLoading = true;
    notifyListeners();

    try {
      if (isSignup) {
        final fullName = [firstName.trim(), lastName.trim()].where((e) => e.isNotEmpty).join(' ');
        final res = await _auth.signUp(email: email, password: password, fullName: fullName);
        if (res.session == null) {
          _success = 'Account created! Check your inbox for the confirmation email, then sign in.';
        }
      } else {
        await _auth.signInWithPassword(email: email, password: password);
      }
      return true;
    } on AuthException catch (e) {
      final lower = e.message.toLowerCase();
      if (lower.contains('invalid login credentials')) {
        _error = 'Incorrect email or password. Please check and try again.';
      } else if (lower.contains('already registered') || lower.contains('duplicate')) {
        _error = 'An account with this email already exists. Please sign in instead.';
      } else {
        _error = e.message;
      }
      return false;
    } catch (e) {
      _error = e.toString();
      return false;
    } finally {
      _isLoading = false;
      notifyListeners();
    }
  }
}
