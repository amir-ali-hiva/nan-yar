import 'package:flutter_test/flutter_test.dart';
import 'package:nanyar/capacity.dart';

void main() {
  test('shared consumption within one line and independent limits across lines',
      () {
    final window = {
      'remaining': 6,
      'pools': [
        {
          'products': [1, 2],
          'remaining': 2
        },
        {
          'products': [3],
          'remaining': 4
        }
      ]
    };
    expect(fitsWindow(window, {1: 2, 2: 1}), isFalse);
    expect(fitsWindow(window, {1: 2, 3: 4}), isTrue);
    expect(fitsWindow(window, {4: 1}), isFalse);
    expect(fitsWindow({'remaining': 2}, {1: 1, 2: 1}), isTrue);
    expect(
        availability(window, [
          {'id': 1, 'name': 'Bread', 'units': 2}
        ]),
        'Bread • ۱');
  });
}
