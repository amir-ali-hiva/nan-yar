import 'package:flutter_test/flutter_test.dart';
import 'package:nanyar/nearby.dart';
import 'package:nanyar/api.dart';

void main() {
  test(
      'only public points provide distances and other shops use visible locality',
      () {
    final origin = <String, dynamic>{
      'latitude': 0,
      'longitude': 0,
      'city': 'A',
      'area': 'B',
      'province': 'P'
    };
    final list = <Json>[
      {'id': 4, 'city': 'A', 'area': 'B', 'province': 'Q'},
      {'id': 2, 'city': 'A', 'area': 'B', 'latitude': 0, 'longitude': 0},
      {'id': 3, 'city': 'A', 'area': '', 'public_point': []},
      {
        'id': 1,
        'public_point': [0, 1]
      },
      {
        'id': 5,
        'public_point': [0, 0]
      },
    ];
    expect(publicDistance(list[1], origin), isNull);
    expect(publicDistance(list[3], origin), closeTo(111.195, 0.001));
    expect(publicDistance(list[3], {}), isNull);
    list.sort((a, b) => compareNearby(a, b, origin));
    expect(list.map((e) => e['id']), [5, 1, 2, 3, 4]);
  });
}
