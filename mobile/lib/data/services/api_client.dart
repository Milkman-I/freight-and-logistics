import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import '../../config/app_config.dart';

class ApiException implements Exception {
  const ApiException({required this.status, required this.code, required this.message});

  final int status;
  final String code;
  final String message;

  @override
  String toString() => message;
}

typedef TokenProvider = Future<String?> Function();

class ApiClient {
  ApiClient({required TokenProvider tokenProvider, http.Client? httpClient, String? baseUrl})
    : _tokenProvider = tokenProvider, // ignore: prefer_initializing_formals
      _http = httpClient ?? http.Client(),
      _baseUrl = (baseUrl ?? AppConfig.apiBaseUrl).replaceAll(RegExp(r'/+$'), '');

  final TokenProvider _tokenProvider;
  final http.Client _http;
  final String _baseUrl;

  Future<dynamic> get(String path, {bool auth = true}) => _request('GET', path, auth: auth);

  Future<dynamic> post(String path, {Object? body, bool auth = true}) =>
      _request('POST', path, body: body, auth: auth);

  Future<dynamic> delete(String path, {bool auth = true}) => _request('DELETE', path, auth: auth);

  Future<dynamic> _request(String method, String path, {Object? body, required bool auth}) async {
    final headers = <String, String>{'accept': 'application/json'};

    if (body != null) {
      headers['content-type'] = 'application/json; charset=UTF-8';
    }

    if (auth) {
      final token = await _tokenProvider();
      if (token == null || token.isEmpty) {
        throw const ApiException(
          status: 401,
          code: 'missing_bearer_token',
          message: 'Please sign in to continue.',
        );
      }
      headers['authorization'] = 'Bearer $token';
    }

    final uri = Uri.parse('$_baseUrl$path');
    final encodedBody = body != null ? jsonEncode(body) : null;

    late http.Response response;
    try {
      final future = switch (method) {
        'GET' => _http.get(uri, headers: headers),
        'POST' => _http.post(uri, headers: headers, body: encodedBody),
        'DELETE' => _http.delete(uri, headers: headers),
        _ => throw ArgumentError('Unsupported HTTP method: $method'),
      };
      response = await future.timeout(const Duration(seconds: 30));
    } on TimeoutException {
      throw const ApiException(
        status: 504,
        code: 'request_timeout',
        message: 'Request timed out. Please try again.',
      );
    } on http.ClientException {
      throw const ApiException(
        status: 503,
        code: 'network_error',
        message: 'Unable to reach F&L servers. Check your connection.',
      );
    }

    dynamic decoded;
    if (response.body.isNotEmpty) {
      try {
        decoded = jsonDecode(response.body);
      } catch (_) {
        decoded = null;
      }
    }

    if (response.statusCode >= 200 && response.statusCode < 300) {
      return decoded;
    }

    final map = decoded is Map<String, dynamic> ? decoded : const <String, dynamic>{};
    final message = (map['message'] ?? map['detail'] ?? 'Request failed (${response.statusCode}).')
        .toString();
    final code = (map['code'] ?? 'api_error').toString();

    throw ApiException(status: response.statusCode, code: code, message: message);
  }
}
