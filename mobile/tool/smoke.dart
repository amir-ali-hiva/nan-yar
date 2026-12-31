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
    final options = await buyer.call('quote/options', {
      'business': shop['id'],
      'slots': [0],
      'total': product['price'],
      'items': [
        {'quantity': 1, 'product': product['id']}
      ]
    });
    check(options.length == 1 && options.first['slot'] == 0);
    check(options.first['total'] == product['price']);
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
    await seller.call('seller/${shop["id"]}/coverage', {
      'province': 'Test',
      'latitude': 35,
      'longitude': 51,
      'bands': [
        {'km': 3, 'fee': 7, 'transport_minutes': 10}
      ]
    });
    final address = await buyer.call('addresses', {
      'city': shop['city'],
      'area': shop['area'],
      'details': 'Test unit',
      'latitude': 35.01,
      'longitude': 51,
      'instructions': 'Test bell'
    });
    final quote = (await buyer.call('delivery-quotes/${shop["id"]}')).single;
    check(quote['id'] == address['id'] &&
        quote['fee'] == 7 &&
        quote['minutes'] == 10);
    final delivery = await buyer.call('purchases', {
      'business': shop['id'],
      'request_id': const Uuid().v4(),
      'address': address['id'],
      'total': product['price'] + quote['fee'],
      'items': [
        {'quantity': 1, 'product': product['id']}
      ]
    });
    final detail = 'purchases/${delivery["id"]}';
    var current = await seller.call(detail);
    check(
        !current.containsKey('point') && !current.containsKey('instructions'));
    for (final action in ['accept', 'prepare', 'ready', 'dispatch']) {
      current = await seller.call(
          '$detail/actions', {'action': action, 'version': current['version']});
      check(current['instructions'] == 'Test bell' &&
          current['point'].first == 35.01 &&
          !current.containsKey('code'));
    }
    final handed = await seller.call('$detail/actions', {
      'action': 'deliver',
      'version': current['version'],
      'code': (await buyer.call(detail))['code']
    });
    check(handed['state'] == 'completed' &&
        !handed.containsKey('destination') &&
        !handed.containsKey('instructions') &&
        !handed.containsKey('point'));
    await seller.call('auth/logout', {});
    await buyer.call('auth/logout', {});
  } finally {
    buyer.dispose();
    seller.dispose();
  }
}
