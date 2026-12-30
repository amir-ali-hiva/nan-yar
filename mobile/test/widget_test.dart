import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nanyar/ui.dart';
import 'package:nanyar/api.dart';
import 'package:nanyar/main.dart';
import 'package:nanyar/support.dart';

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

class Devices extends Fixture {
  bool revoked = false;
  bool offline = false;
  @override
  Future<dynamic> call(String path, [Json? body, String? method]) async {
    if (path == 'catalog') return super.call(path);
    if (path == 'auth/access') {
      if (offline) throw const ApiFailure(503, 'offline');
      if (revoked) {
        token = null;
        throw const ApiFailure(401, 'expired');
      }
      return <String, dynamic>{'revision': 'active'};
    }
    if (path == 'profile')
      return <String, dynamic>{'name': 'Test account', 'phone': '09000000001'};
    if (path == 'staff')
      return <String, dynamic>{'events': [], 'sent': [], 'incoming': []};
    return <Json>[];
  }
}

void main() {
  testWidgets('support dialog removes approved fields at expiry',
      (tester) async {
    await tester.pumpWidget(MaterialApp(
        home: Builder(
            builder: (c) => TextButton(
                onPressed: () => showGrant(
                    c,
                    {
                      'remaining_ms': 1000,
                      'fields': <String, dynamic>{'address': 'Unit'}
                    },
                    Stopwatch()),
                child: const Text('Open')))));
    await tester.tap(find.text('Open'));
    await tester.pumpAndSettle();
    expect(find.textContaining('Unit'), findsOneWidget);
    await tester.pump(const Duration(seconds: 1));
    await tester.pumpAndSettle();
    expect(find.textContaining('Unit'), findsNothing);
  });
  testWidgets('failed access check hides profile until a full refresh',
      (tester) async {
    final api = Devices()..token = 'test';
    await tester.pumpWidget(NanYar(client: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('حساب کاربری'));
    await tester.pumpAndSettle();
    expect(find.text('Test account'), findsOneWidget);
    api.offline = true;
    await tester.pump(const Duration(seconds: 11));
    await tester.pumpAndSettle();
    expect(find.text('Test account'), findsNothing);
    expect(find.byTooltip('اعلان‌ها'), findsNothing);
    api.offline = false;
    await tester.pump(const Duration(seconds: 10));
    await tester.pumpAndSettle();
    expect(find.text('Test account'), findsOneWidget);
    await tester.pumpWidget(const SizedBox());
  });
  testWidgets('remote logout clears account and closes a sensitive dialog',
      (tester) async {
    final api = Devices()..token = 'test';
    await tester.pumpWidget(NanYar(client: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('حساب کاربری'));
    await tester.pumpAndSettle();
    expect(find.text('Test account'), findsOneWidget);
    await tester.tap(find.byTooltip('ویرایش نام'));
    await tester.pumpAndSettle();
    expect(find.byType(AlertDialog), findsOneWidget);
    api.revoked = true;
    await tester.pump(const Duration(seconds: 11));
    await tester.pumpAndSettle();
    expect(find.byType(AlertDialog), findsNothing);
    expect(find.text('Test account'), findsNothing);
    expect(find.text('ورود با شماره موبایل'), findsOneWidget);
    await tester.pumpWidget(const SizedBox());
  });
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
    await tester.tap(find.text('سبدهای خرید من'));
    await tester.pumpAndSettle();
    expect(find.text('مریم'), findsOneWidget);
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
