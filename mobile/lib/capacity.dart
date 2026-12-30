import 'api.dart';
import 'ui.dart';

int unitsAvailable(Json window, int product) {
  final pools = window['pools'] as List? ?? [];
  if (pools.isEmpty) return window['remaining'];
  for (final pool in pools) {
    if (pool['products'].contains(product)) return pool['remaining'];
  }
  return 0;
}

bool fitsWindow(Json window, Map<int, int> demand) {
  final pools = window['pools'] as List? ?? [];
  if (pools.isEmpty)
    return demand.values.fold<int>(0, (a, b) => a + b) <= window['remaining'];
  final remaining = {...demand};
  for (final pool in pools) {
    int used = 0;
    for (final id in pool['products']) {
      used += remaining.remove(id) ?? 0;
    }
    if (used > pool['remaining']) return false;
  }
  return remaining.isEmpty;
}

String availability(Json window, List<Json> products) => products.map((p) {
      final n = unitsAvailable(window, p['id']) ~/ (p['units'] ?? 1);
      return '${p["name"]} • ${fa(n)}';
    }).join('، ');
