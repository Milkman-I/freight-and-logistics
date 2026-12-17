import 'package:dio/dio.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

import '../../core/config/app_config.dart';

class ApiException implements Exception {
  ApiException({
    required this.statusCode,
    required this.code,
    required this.message,
    this.fields,
  });

  final int statusCode;
  final String code;
  final String message;
  final Map<String, dynamic>? fields;

  @override
  String toString() => message;
}

class ApiClient {
  ApiClient({Dio? dio})
      : _dio = dio ??
            Dio(
              BaseOptions(
                baseUrl: AppConfig.apiBaseUrl.replaceAll(RegExp(r'/+$'), ''),
                connectTimeout: const Duration(seconds: 20),
                receiveTimeout: const Duration(seconds: 30),
                headers: const {'Accept': 'application/json'},
              ),
            );

  final Dio _dio;

  Future<dynamic> request(
    String path, {
    String method = 'GET',
    Object? data,
    bool auth = true,
  }) async {
    final headers = <String, dynamic>{};
    if (data != null) {
      headers['Content-Type'] = 'application/json';
    }
    if (auth) {
      final token = Supabase.instance.client.auth.currentSession?.accessToken;
      if (token == null || token.isEmpty) {
        throw ApiException(
          statusCode: 401,
          code: 'missing_bearer_token',
          message: 'Please sign in to continue.',
        );
      }
      headers['Authorization'] = 'Bearer $token';
    }

    try {
      final response = await _dio.request<dynamic>(
        path,
        data: data,
        options: Options(method: method, headers: headers),
      );
      return response.data;
    } on DioException catch (err) {
      if (err.type == DioExceptionType.connectionTimeout ||
          err.type == DioExceptionType.receiveTimeout) {
        throw ApiException(
          statusCode: 504,
          code: 'request_timeout',
          message: 'Request timed out. Please try again.',
        );
      }

      final status = err.response?.statusCode ?? 500;
      final body = err.response?.data;
      if (body is Map<String, dynamic>) {
        final detail = body['detail'];
        if (detail is Map<String, dynamic>) {
          final fields = detail['fields'] is Map<String, dynamic>
              ? detail['fields'] as Map<String, dynamic>
              : null;
          final baseMsg =
              (detail['message'] ?? 'Request failed ($status)').toString();
          final fieldList = fields == null
              ? ''
              : fields.entries
                  .map((e) => '${e.key} (${e.value})')
                  .join(', ');
          throw ApiException(
            statusCode: status,
            code: (detail['code'] ?? 'api_error').toString(),
            message: fieldList.isNotEmpty ? '$baseMsg: $fieldList' : baseMsg,
            fields: fields,
          );
        }
        if (detail is List && detail.isNotEmpty) {
          final first = detail.first;
          final msg = first is Map
              ? (first['msg'] ?? 'Invalid request input.').toString()
              : first.toString();
          throw ApiException(
            statusCode: status,
            code: 'validation_error',
            message: msg,
          );
        }
        throw ApiException(
          statusCode: status,
          code: 'api_error',
          message: (body['message'] ?? 'Request failed ($status)').toString(),
        );
      }

      throw ApiException(
        statusCode: status,
        code: 'network_error',
        message: err.message ?? 'Network error. Check your connection.',
      );
    }
  }
}
