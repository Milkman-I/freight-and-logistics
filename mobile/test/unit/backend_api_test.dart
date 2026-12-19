import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:fandl_mobile/data/services/api_client.dart';
import 'package:fandl_mobile/data/services/backend_api.dart';
import 'package:flutter_test/flutter_test.dart';

typedef _MockHandler = Future<ResponseBody> Function(RequestOptions options);

class _StubAdapter implements HttpClientAdapter {
  _StubAdapter(this.handler);

  final _MockHandler handler;

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) => handler(options);

  @override
  void close({bool force = false}) {}
}

ResponseBody _jsonBody(Object data, {int statusCode = 200}) {
  return ResponseBody.fromString(
    jsonEncode(data),
    statusCode,
    headers: {
      Headers.contentTypeHeader: [Headers.jsonContentType],
    },
  );
}

BackendApi _makeApi(_MockHandler handler) {
  final dio = Dio(BaseOptions(baseUrl: 'https://api.test'));
  dio.httpClientAdapter = _StubAdapter(handler);
  return BackendApi(client: ApiClient(dio: dio));
}

ApiClient _makeClient(_MockHandler handler) {
  final dio = Dio(BaseOptions(baseUrl: 'https://api.test'));
  dio.httpClientAdapter = _StubAdapter(handler);
  return ApiClient(dio: dio);
}

void main() {
  group('BackendApi meta endpoints', () {
    test('getRuntimeConfig parses /api/meta/config', () async {
      final api = _makeApi((options) async {
        expect(options.path, '/api/meta/config');
        expect(options.method, 'GET');
        return _jsonBody({
          'default_settlement_rail': 'base',
          'is_sandbox': false,
          'enable_sandbox_tools': false,
        });
      });
      final cfg = await api.getRuntimeConfig();
      expect(cfg.defaultSettlementRail, 'base');
      expect(cfg.isSandbox, isFalse);
      expect(cfg.enableSandboxTools, isFalse);
    });

    test('getCategories formats missing names and skips empty codes', () async {
      final api = _makeApi((options) async {
        expect(options.path, '/api/meta/categories?account_type=business');
        return _jsonBody({
          'items': [
            {'code': 'freight_logistics'},
            {'code': 'import_export', 'name': 'Import & Export'},
            {'code': ''},
          ],
        });
      });
      final cats = await api.getCategories('business');
      expect(cats.map((c) => c.code), ['freight_logistics', 'import_export']);
      expect(cats.first.name, 'Freight Logistics');
      expect(cats.last.name, 'Import & Export');
    });

    test('getCountries filters unsupported and sorts alphabetically', () async {
      final api = _makeApi((_) async {
        return _jsonBody({
          'items': [
            {'code2': 'US', 'nameIso': 'United States', 'isSupported': true},
            {'code2': 'XX', 'nameIso': 'Blocked', 'isSupported': false},
            {'code': 'AE', 'name': 'United Arab Emirates'},
          ],
        });
      });
      final countries = await api.getCountries();
      expect(countries.map((c) => c.code), ['AE', 'US']);
    });

    test(
      'getChannelsBundle handles Map schemas, dedupes, and sorts priority',
      () async {
        final api = _makeApi((options) async {
          expect(options.path, '/api/meta/channels?only_available=false');
          return _jsonBody({
            'channels': [
              {
                'type': 'static_deposit',
                'accountType': 'any',
                'currencyCode': 'USDC',
                'rail': 'base',
              },
              {
                'type': 'static_deposit',
                'accountType': 'individual',
                'currencyCode': 'GBP',
                'rail': 'uk',
                'railSettings': {
                  'schemas': {'bank_uk': true, 'crypto_evm': false},
                },
                'endorsementsRequired': ['gbp_bank_v1'],
              },
              {
                'type': 'static_deposit',
                'accountType': 'business',
                'currencyCode': 'USD',
                'rail': 'ach',
                'railSettings': {
                  'schemas': ['bank_us'],
                },
                'endorsementsRequired': {'usd_pr_bank_v1': true},
              },
              {
                'type': 'static_deposit',
                'accountType': 'business',
                'currencyCode': 'USD',
                'rail': 'wire',
                'railSettings': {
                  'schemas': ['bank_us'],
                },
                'endorsementsRequired': ['usd_pr_bank_v1', 'extra_v1'],
              },
              {
                'type': 'withdrawal',
                'accountType': 'any',
                'currencyCode': 'EUR',
                'rail': 'sepa',
                'railSettings': {
                  'schemas': ['bank_sepa'],
                  'purposeCodes': ['invoice'],
                },
              },
            ],
          });
        });

        final bundle = await api.getChannelsBundle(
          accountType: 'business',
          onlyAvailable: false,
          preferredCurrency: 'USDC',
        );
        // GBP individual-only channel excluded; USD deduplicated & merged
        expect(bundle.bankChannels, hasLength(1));
        expect(bundle.bankChannels.first.currencyIn, 'USD');
        expect(bundle.bankChannels.first.currencyOut, 'USDC');
        expect(bundle.bankChannels.first.endorsementsRequired, [
          'usd_pr_bank_v1',
          'extra_v1',
        ]);
        expect(bundle.withdrawalChannels, hasLength(1));
        expect(bundle.withdrawalChannels.first.rail, 'sepa');
        expect(bundle.withdrawalChannels.first.purposeCodes, ['invoice']);
      },
    );
  });

  group('ApiClient error handling', () {
    test('parses FastAPI structured detail error with fields', () async {
      final client = _makeClient((_) async {
        return _jsonBody({
          'detail': {
            'code': 'endorsement_required',
            'message': 'Required endorsements not approved yet',
            'fields': {
              'missing_endorsements': ['usd_pr_bank_v1'],
            },
          },
        }, statusCode: 400);
      });

      await expectLater(
        () => client.request(
          '/api/virtual-accounts',
          method: 'POST',
          auth: false,
        ),
        throwsA(
          isA<ApiException>()
              .having((e) => e.statusCode, 'statusCode', 400)
              .having((e) => e.code, 'code', 'endorsement_required')
              .having(
                (e) => e.fields?['missing_endorsements'],
                'missing_endorsements',
                ['usd_pr_bank_v1'],
              ),
        ),
      );
    });

    test('parses Pydantic validation error list', () async {
      final client = _makeClient((_) async {
        return _jsonBody({
          'detail': [
            {'msg': 'Field required'},
          ],
        }, statusCode: 422);
      });

      await expectLater(
        () => client.request('/api/transfers', method: 'POST', auth: false),
        throwsA(
          isA<ApiException>()
              .having((e) => e.statusCode, 'statusCode', 422)
              .having((e) => e.code, 'code', 'validation_error')
              .having((e) => e.message, 'message', 'Field required'),
        ),
      );
    });

    test('maps timeout exceptions to 504 request_timeout', () async {
      final client = _makeClient((options) async {
        throw DioException(
          requestOptions: options,
          type: DioExceptionType.receiveTimeout,
        );
      });

      await expectLater(
        () => client.request('/api/meta/config', auth: false),
        throwsA(
          isA<ApiException>()
              .having((e) => e.statusCode, 'statusCode', 504)
              .having((e) => e.code, 'code', 'request_timeout'),
        ),
      );
    });

    test('handles generic message body and raw network error', () async {
      final messageClient = _makeClient(
        (_) async => _jsonBody({'message': 'Service down'}, statusCode: 503),
      );
      await expectLater(
        () => messageClient.request('/api/meta/config', auth: false),
        throwsA(
          isA<ApiException>()
              .having((e) => e.statusCode, 'statusCode', 503)
              .having((e) => e.message, 'message', 'Service down'),
        ),
      );

      final netClient = _makeClient((options) async {
        throw DioException(requestOptions: options, message: 'No internet');
      });
      await expectLater(
        () => netClient.request('/api/meta/config', auth: false),
        throwsA(
          isA<ApiException>()
              .having((e) => e.code, 'code', 'network_error')
              .having((e) => e.message, 'message', 'No internet'),
        ),
      );
    });
  });

  group('BackendApi.extractStringList', () {
    test('extracts cleanly from lists, maps, nulls, and primitives', () {
      expect(BackendApi.extractStringList(['ach', ' wire ', '']), [
        'ach',
        'wire',
      ]);
      expect(
        BackendApi.extractStringList({'bank_us': true, 'bank_sepa': false}),
        ['bank_us', 'bank_sepa'],
      );
      expect(BackendApi.extractStringList(null), isEmpty);
      expect(BackendApi.extractStringList(999), isEmpty);
    });
  });
}
