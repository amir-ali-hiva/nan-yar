import 'dart:math' as math;

import 'api.dart';

double? publicDistance(Json shop, Json address) {
  final point = shop['public_point'];
  final lat = address['latitude'], lon = address['longitude'];
  if (point is! List ||
      point.length != 2 ||
      lat is! num ||
      lon is! num ||
      point[0] is! num ||
      point[1] is! num) return null;
  final otherLat = point[0] as num, otherLon = point[1] as num;
  if ([lat, lon, otherLat, otherLon].any((x) => !x.isFinite) ||
      lat.abs() > 90 ||
      otherLat.abs() > 90 ||
      lon.abs() > 180 ||
      otherLon.abs() > 180) return null;
  const rad = math.pi / 180;
  final a = lat * rad, b = otherLat * rad;
  final x = math.pow(math.sin((b - a) / 2), 2) +
      math.cos(a) *
          math.cos(b) *
          math.pow(math.sin((otherLon - lon) * rad / 2), 2);
  return 12742 * math.asin(math.sqrt(x.clamp(0, 1)));
}

int locality(Json shop, Json address) {
  if (shop['city'] != address['city'] ||
      (shop['province'] != address['province'] &&
          (shop['province'] ?? '') != '' &&
          (address['province'] ?? '') != '')) return 2;
  return (shop['area'] ?? '') != '' && shop['area'] == address['area'] ? 0 : 1;
}

int compareNearby(Json a, Json b, Json address) {
  final x = publicDistance(a, address), y = publicDistance(b, address);
  if (x != null && y != null && x != y) return x.compareTo(y);
  if ((x == null) != (y == null)) return x == null ? 1 : -1;
  final diff = locality(a, address).compareTo(locality(b, address));
  return diff != 0 ? diff : (a['id'] as int).compareTo(b['id']);
}
