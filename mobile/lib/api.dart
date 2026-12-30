import 'dart:convert';
import 'dart:io';

const kDebugMode = !bool.fromEnvironment('dart.vm.product') &&
    !bool.fromEnvironment('dart.vm.profile');

typedef Json = Map<String, dynamic>;

class ApiFailure {
  final int status;
  final String message;
  const ApiFailure(this.status, this.message);
  @override
  String toString() => message;
}

class Api {
  static const root = String.fromEnvironment('API_URL',
      defaultValue: kDebugMode ? 'http://10.0.2.2:8000/api/v1' : '');
  final _http = HttpClient()..connectionTimeout = const Duration(seconds: 10);
  String? token;

  Future<dynamic> call(String path, [Json? body, String? method]) async {
    if (root.isEmpty || (!kDebugMode && !root.startsWith('https://'))) {
      throw 'نشانی امن سرویس تنظیم نشده است';
    }
    final bearer = token;
    try {
      final request = await _http.openUrl(
          method ?? (body == null ? 'GET' : 'POST'), Uri.parse('$root/$path'));
      request.followRedirects = false;
      if (bearer != null)
        request.headers.set('Authorization', 'Bearer $bearer');
      if (body != null) {
        request.headers.contentType = ContentType.json;
        final bytes = utf8.encode(jsonEncode(body));
        request.contentLength = bytes.length;
        request.add(bytes);
      }
      final response =
          await request.close().timeout(const Duration(seconds: 20));
      final raw = await utf8.decoder
          .bind(response)
          .join()
          .timeout(const Duration(seconds: 20));
      if (bearer != token) throw const ApiFailure(401, 'نشست تغییر کرده است');
      if (response.statusCode == 401) token = null;
      final data = raw.isEmpty ? null : jsonDecode(raw);
      if (response.statusCode < 200 || response.statusCode >= 300) {
        throw ApiFailure(
            response.statusCode,
            data is Map && data['detail'] != null
                ? data['detail'].toString()
                : 'اطلاعات ارسالی را بررسی کنید');
      }
      return data;
    } on Exception {
      throw 'ارتباط با نان‌یار برقرار نشد. دوباره تلاش کنید.';
    }
  }

  void dispose() => _http.close(force: true);
}
