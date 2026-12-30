import 'package:nanyar/api.dart';
import 'package:uuid/uuid.dart';

Future<void> signIn(Api api, String phone) async {
  final login = await api.call('auth/start', {'phone': phone});
  final result = await api
      .call('auth/verify', {'phone': phone, 'code': login['local_code']});
  api.token = result['token'];
}

void check(bool result) {
  if (!result) throw StateError('Unexpected workflow response');
}

Future<void> main() async {
  if (!Api.root.startsWith('http://127.0.0.1:'))
    throw StateError('Local test only');
  final buyer = Api(), seller = Api();
  try {
    final catalog = await buyer.call('catalog') as List;
    await signIn(buyer, '09000000009');
    await signIn(seller, '09000000002');
    final shop = catalog.firstWhere((s) => s['kind'] == 'bakery');
    final product = shop['products'].first;
    await buyer.call('cart', {'product': product['id'], 'quantity': 1}, 'PUT');
    check((await buyer.call('cart')).length == 1);
    final order = await buyer.call('purchases', {
      'business': shop['id'],
      'request_id': const Uuid().v4(),
      'total': product['price'],
      'items': [
        {'quantity': 1, 'product': product['id']}
      ]
    });
    check((await buyer.call('cart')).isEmpty);
    final path = 'purchases/${order["id"]}/actions';
    for (final action in ['accept', 'prepare', 'ready']) {
      final rows = (await seller.call('seller')).first['purchases'];
      final row = rows.firstWhere((x) => x['id'] == order['id']);
      check(!row.containsKey('code'));
      await seller.call(path, {'version': row['version'], 'action': action});
    }
    final ready = (await buyer.call('purchases')).first;
    check(ready['state'] == 'ready' && ready.containsKey('pickup'));
    final payment = 'purchases/${order["id"]}/payment';
    await seller
        .call('$payment/collect', {'amount': order['total'], 'method': 'cash'});
    final receipt = await buyer.call('$payment/confirm', {});
    check(receipt['confirmed'] == true);
    await seller.call(path, {
      'version': ready['version'],
      'action': 'deliver',
      'code': ready['code']
    });
    final done = (await buyer.call('purchases')).first;
    check(done['state'] == 'completed' && !done.containsKey('pickup'));
    check((await buyer.call('notifications')).first['action'] == 'completed');
    await seller.call('auth/logout', {});
    await buyer.call('auth/logout', {});
  } finally {
    buyer.dispose();
    seller.dispose();
  }
}
