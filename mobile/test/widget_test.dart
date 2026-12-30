import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nanyar/ui.dart';
import 'package:nanyar/api.dart';
import 'package:nanyar/main.dart';

class Fixture extends Api {
  @override
  Future<dynamic> call(String path, [Json? body, String? method]) async {
    if (path == 'catalog')
      return [
        for (final kind in ['subsidized', 'home'])
          <String, dynamic>{
            'id': kind == 'home' ? 2 : 1,
            'kind': kind,
            'name': kind == 'home' ? 'مریم' : 'بهار',
            'city': 'تهران',
            'area': 'مرکز',
            'per_order': 5,
            'products': [
              <String, dynamic>{
                'id': kind == 'home' ? 2 : 1,
                'price': 5000,
                'stock': 9,
                'name': 'لواش',
                'ingredients': 'گندم',
                'description': ''
              }
            ],
            'windows': [
              <String, dynamic>{
                'id': 1,
                'start': '2027-01-01T04:30:00Z',
                'remaining': 10
              }
            ]
          }
      ];
    throw StateError(path);
  }
}

void main() {
  testWidgets('customer home switches services on a narrow phone',
      (tester) async {
    tester.view.physicalSize = const Size(340, 740);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(NanYar(client: Fixture()));
    await tester.pumpAndSettle();
    expect(find.text('بهار'), findsOneWidget);
    await tester.tap(find.text('خرید نان'));
    await tester.pumpAndSettle();
    expect(find.text('مریم'), findsOneWidget);
    await tester.tap(find.byTooltip('افزودن'));
    await tester.pumpAndSettle();
    expect(find.text('ورود برای ادامه'), findsOneWidget);
  });
  test('Toman and Tehran date', () {
    expect(money(145000), '۱۴۵٬۰۰۰ تومان');
    expect(when('2025-03-20T20:30:00Z'), contains('۱ فروردین'));
  });
  testWidgets('service accessible and tappable in RTL', (tester) async {
    var tapped = false;
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Directionality(
                textDirection: TextDirection.rtl,
                child: Row(children: [
                  ServiceBanner(
                      market: false, active: true, onTap: () => tapped = true)
                ])))));
    await tester.tap(find.text('نوبت نان'));
    expect(tapped, isTrue);
  });
}
