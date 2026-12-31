import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nanyar/amendment.dart';

void main() {
  testWidgets('show changed declarations and remove substitute before consent',
      (tester) async {
    final row = <String, dynamic>{
      'fee': 2,
      'amendment': {
        'expires':
            DateTime.now().add(const Duration(minutes: 10)).toIso8601String(),
        'reason': 'loss',
        'original': [
          {
            'line': 4,
            'quantity': 2,
            'name': 'A',
            'price': 10,
            'ingredients': 'wheat',
            'allergens': null
          }
        ],
        'proposed': [
          {
            'line': 4,
            'keep': 1,
            'substitute': {
              'name': 'B',
              'price': 8,
              'quantity': 1,
              'ingredients': 'corn',
              'allergens': 'sesame'
            }
          }
        ]
      }
    };
    List? removed;
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SingleChildScrollView(
                child: AmendmentCard(
                    row: row,
                    busy: false,
                    seller: false,
                    send: (action, data) async {
                      expect(action, 'accept_change');
                      removed = data['removed'];
                    })))));
    expect(find.text('تغییر در مواد حساسیت‌زا'), findsOneWidget);
    expect(find.text('تغییر در ترکیبات'), findsOneWidget);
    expect(find.textContaining('ثبت نشده'), findsOneWidget);
    expect(find.textContaining('۲۰ تومان'), findsOneWidget);
    await tester.tap(find.byType(Checkbox));
    await tester.pumpAndSettle();
    expect(find.textContaining('۱۲ تومان'), findsOneWidget);
    await tester.tap(find.text('پذیرش تغییرات'));
    expect(removed, [4]);
    await tester.pumpWidget(const SizedBox());
  });
}
