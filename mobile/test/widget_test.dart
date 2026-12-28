import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nanyar/ui.dart';

void main() {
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
