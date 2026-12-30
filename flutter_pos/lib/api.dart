import 'package:dio/dio.dart';

import 'models.dart';
import 'transport.dart';

class PosApi {
  PosApi(this.site, {this.sid, this.csrf}) {
    dio = Dio(
      BaseOptions(
        baseUrl: site,
        connectTimeout: const Duration(seconds: 12),
        receiveTimeout: const Duration(seconds: 35),
        headers: {'Accept': 'application/json'},
      ),
    );
    configureTransport(dio);
    dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) {
          if (!browserTransport && sid != null) {
            options.headers['Cookie'] = 'sid=$sid';
          }
          if (csrf != null) options.headers['X-Frappe-CSRF-Token'] = csrf;
          handler.next(options);
        },
      ),
    );
  }
  final String site;
  late final Dio dio;
  String? sid;
  String? csrf;
  static const prefix = '/api/method/pharmacy_bd.mobile.api.';

  Future<Json> login(String user, String password) async {
    final response = await dio.post(
      '/api/method/login',
      data: {'usr': user, 'pwd': password},
    );
    if (!browserTransport) {
      for (final cookie in response.headers['set-cookie'] ?? <String>[]) {
        final match = RegExp(r'(?:^|\s)sid=([^;]+)').firstMatch(cookie);
        if (match != null) sid = match.group(1);
      }
      if (sid == null) {
        throw Exception(
          'Server did not return a session. Check your site URL.',
        );
      }
    }
    return bootstrap();
  }

  Future<Json> bootstrap() async {
    final data = Json.from(await call('bootstrap') as Map);
    csrf = data['csrf_token'];
    return data;
  }

  Future<dynamic> call(String method, {Json? data, bool post = false}) async {
    try {
      final response = post
          ? await dio.post('$prefix$method', data: data)
          : await dio.get('$prefix$method', queryParameters: data);
      return response.data['message'];
    } on DioException catch (error) {
      final body = error.response?.data;
      if (error.response == null || (error.response?.statusCode ?? 0) >= 500) {
        throw NetworkFailure();
      }
      var message = 'Request failed (${error.response?.statusCode}).';
      if (body is Map) {
        message = '${body['exception'] ?? body['message'] ?? message}';
        message = message.replaceFirst(RegExp(r'^[\w.]+: '), '');
        message = message.replaceAll(RegExp('<[^>]*>'), '');
      }
      throw Exception(message);
    }
  }
}

class NetworkFailure implements Exception {
  @override
  String toString() =>
      'Cannot reach your pharmacy. Check your connection and try again.';
}
