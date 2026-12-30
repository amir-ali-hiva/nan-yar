import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nanyar/api.dart';
import 'package:nanyar/seller.dart';

void main() {
  testWidgets('exact publication requires a second explicit action',
      (tester) async {
    Json? sent;
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Builder(
                builder: (context) => TextButton(
                    onPressed: () => editPrivacy(context, {
                          'privacy': {
                            'visibility': 'C',
                            'city': 'City',
                            'area': 'Area',
                            'pickup': 'Street',
                            'separate_pickup': '',
                            'pickup_enabled': true
                          },
                          'coverage': {'latitude': 35, 'longitude': 51}
                        }, (action, data) async {
                          expect(action, 'privacy');
                          sent = data;
                        }),
                    child: const Text('Open'))))));
    Future<void> tap(String label) async {
      await tester.ensureVisible(find.text(label));
      await tester.tap(find.text(label));
      await tester.pumpAndSettle();
    }

    await tap('Open');
    expect(find.text('نمای عمومی • City • Area'), findsOneWidget);
    await tap('نشانی و مختصات عمومی');
    await tap('ذخیره');
    expect(sent, isNull);
    expect(find.textContaining('Street • 35, 51'), findsOneWidget);
    await tap('بازگشت');
    expect(sent, isNull);
    await tap('Open');
    await tap('نشانی و مختصات عمومی');
    await tap('ذخیره');
    await tap('انتشار عمومی');
    expect(sent?['confirm'], isTrue);
    expect(sent?['visibility'], 'D');
  });

  testWidgets('coverage accepts Persian decimal coordinates and free delivery',
      (tester) async {
    Json? sent;
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Builder(
                builder: (context) => TextButton(
                    onPressed: () => editCoverage(context, {'bands': []},
                            (action, data) async {
                          expect(action, 'coverage');
                          sent = data;
                        }),
                    child: const Text('Open'))))));
    Future<void> tap(String label) async {
      await tester.tap(find.text(label));
      await tester.pumpAndSettle();
    }

    Future<void> fill(List<String> values) async {
      for (var i = 0; i < values.length; i++) {
        await tester.enterText(find.byType(TextFormField).at(i), values[i]);
      }
      await tap('ثبت');
    }

    await tap('Open');
    await fill(['P', '۳۵٫۵', '۵۱']);
    await tap('افزودن یا جایگزینی بازه');
    await fill(['۲٫۵', '۰', '۱۵']);
    await tap('ذخیره');
    expect(sent?['latitude'], 35.5);
    expect(sent?['bands'], [
      {'km': 2.5, 'fee': 0, 'transport_minutes': 15}
    ]);
  });
}
