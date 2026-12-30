import 'dart:convert';
import 'package:uuid/uuid.dart';
import 'api.dart';

class CheckoutJournal {
  final Future<String?> Function(String) read;
  final Future<void> Function(String, String) write;
  final Future<void> Function(String) remove;
  const CheckoutJournal(
      {required this.read, required this.write, required this.remove});

  Future<Json?> pending(String key) async {
    final raw = await read(key);
    return raw == null ? null : jsonDecode(raw) as Json;
  }

  Future<Json> send(String key, Json draft, Api api) async {
    final prior = await pending(key);
    if (prior != null && jsonEncode(prior) != jsonEncode(draft)) {
      throw 'ابتدا وضعیت درخواست قبلی را مشخص کنید';
    }
    final payload = prior ?? {...draft, 'request_id': const Uuid().v4()};
    if (prior == null) await write(key, jsonEncode(payload));
    try {
      final result = await api.call('purchases', payload) as Json;
      await remove(key);
      return result;
    } on ApiFailure catch (error) {
      if ([400, 403, 404, 409].contains(error.status)) await remove(key);
      rethrow;
    }
  }
}
