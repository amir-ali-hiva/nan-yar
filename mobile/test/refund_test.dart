import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nanyar/payment.dart';

void main() {
  testWidgets('only buyer may accept a reduced refund and must confirm it',
      (tester) async {
    String? sent;
    Widget panel(bool seller) => MaterialApp(
            home: Scaffold(
                body: SingleChildScrollView(
                    child: PaymentPanel(
                        row: {
              'total': 30,
              'receipt': <String, dynamic>{
                'amount': 30,
                'method': 'cash',
                'issued': '2026-01-01T10:00:00Z',
                'corrections': [],
                'disputed': false,
                'confirmed': false,
                'refunds': [
                  {
                    'id': 4,
                    'amount': 20,
                    'reason': 'Test',
                    'requested': 20,
                    'offered': 12,
                    'status': 'offered'
                  }
                ]
              }
            },
                        seller: seller,
                        manager: seller,
                        busy: false,
                        send: (action, data) async {
                          sent = action;
                          expect(data['id'], 4);
                        }))));
    await tester.pumpWidget(panel(true));
    expect(find.textContaining('پذیرش پیشنهاد'), findsNothing);
    await tester.pumpWidget(panel(false));
    await tester.tap(find.textContaining('پذیرش پیشنهاد'));
    await tester.pumpAndSettle();
    expect(sent, isNull);
    await tester.tap(find.text('تأیید'));
    await tester.pumpAndSettle();
    expect(sent, 'accept_offer');
  });
}
