import 'dart:async';
import 'package:material_ui/material_ui.dart';
import 'api.dart';
import 'ui.dart';

const fieldNames = {'address': 'نشانی', 'phone': 'تلفن', 'point': 'مختصات'};

Future<Json?> accessRequest(BuildContext context, List fields) async {
  final chosen = <String>{};
  final ok = await showDialog<bool>(
      context: context,
      builder: (c) => StatefulBuilder(
          builder: (c, update) => AlertDialog(
                  title: const Text(
                      'فقط اطلاعات ضروری برای رسیدگی به اختلاف را انتخاب کنید'),
                  content: SingleChildScrollView(
                      child: Column(mainAxisSize: MainAxisSize.min, children: [
                    for (final key in fields)
                      CheckboxListTile(
                          value: chosen.contains(key),
                          title: Text(fieldNames[key]!),
                          onChanged: (v) => update(() {
                                if (v == true) {
                                  chosen.add(key);
                                } else {
                                  chosen.remove(key);
                                }
                              }))
                  ])),
                  actions: [
                    TextButton(
                        onPressed: () => Navigator.pop(c),
                        child: const Text('بازگشت')),
                    FilledButton(
                        onPressed: chosen.isEmpty
                            ? null
                            : () => Navigator.pop(c, true),
                        child: const Text('ادامه'))
                  ])));
  if (ok != true || !context.mounted) return null;
  final reason = await ask(context, 'علت نیاز به دسترسی موقت', numeric: false);
  if (reason == null || reason.trim().isEmpty) return null;
  return {'action': 'request', 'fields': chosen.toList(), 'reason': reason};
}

Future<void> showGrant(
    BuildContext context, Json data, Stopwatch elapsed) async {
  final duration =
      Duration(milliseconds: data['remaining_ms']) - elapsed.elapsed;
  if (duration <= Duration.zero) return;
  final Json fields = data['fields'];
  final navigator = Navigator.of(context, rootNavigator: true);
  final route = DialogRoute<void>(
      context: context,
      builder: (c) => AlertDialog(
              title: const Text('دسترسی موقت • مشاهده ثبت شد'),
              content: SingleChildScrollView(
                  child: Column(mainAxisSize: MainAxisSize.min, children: [
                for (final entry in fields.entries)
                  Text('${fieldNames[entry.key]} • ${entry.value}')
              ])),
              actions: [
                TextButton(
                    onPressed: () => Navigator.pop(c),
                    child: const Text('بستن'))
              ]));
  final timer = Timer(duration, () {
    if (route.isActive) navigator.removeRoute(route);
  });
  try {
    await navigator.push(route);
  } finally {
    timer.cancel();
  }
}
