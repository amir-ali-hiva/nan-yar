import 'package:flutter_test/flutter_test.dart';
import 'package:nanyar/api.dart';
import 'package:nanyar/checkout.dart';

class Transport extends Api {
  final requests = <Json>[];
  @override
  Future<dynamic> call(String path, [Json? body, String? method]) async {
    requests.add(body!);
    if (requests.length == 1) throw 'lost response';
    if (requests.length == 3) throw const ApiFailure(409, 'stock');
    return <String, dynamic>{'id': 1};
  }
}

void main() {
  test(
      'recover exactly the saved intent across restarts and isolate account keys',
      () async {
    final store = <String, String>{};
    CheckoutJournal restart() => CheckoutJournal(
        read: (k) async => store[k],
        write: (k, v) async {
          store[k] = v;
        },
        remove: (k) async {
          store.remove(k);
        });
    final api = Transport();
    addTearDown(api.dispose);
    await expectLater(
        restart().send('a', {'address': 1}, api), throwsA('lost response'));
    expect(await restart().pending('b'), isNull);
    await expectLater(
        restart().send('a', {'address': 2}, api), throwsA(isA<String>()));
    await restart().send('a', (await restart().pending('a'))!, api);
    expect(api.requests[0], equals(api.requests[1]));
    expect(store, isEmpty);
    await expectLater(
        restart().send('a', {'address': 2}, api), throwsA(isA<ApiFailure>()));
    expect(store, isEmpty);
    expect(api.requests[2]['request_id'], isNot(api.requests[0]['request_id']));
  });
}
