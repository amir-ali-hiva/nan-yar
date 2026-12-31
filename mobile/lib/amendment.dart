import 'dart:async';
import 'package:material_ui/material_ui.dart';
import 'api.dart';
import 'ui.dart';

Future<Json?> proposeChange(BuildContext context, Json row, Json shop) async {
  final reason = await ask(context, 'علت کسری موجودی',
      numeric: false, hint: 'فقط یک پیشنهاد مجاز است.');
  if (reason == null || reason.isEmpty) return null;
  final changes = <Json>[];
  for (final line in row['items']) {
    if (line['stock'] != true) continue;
    if (!context.mounted) return null;
    final input = await ask(context, '${line["name"]} • تعداد قابل تحویل',
        initial: line['quantity'].toString());
    if (input == null || !context.mounted) return null;
    final keep = int.tryParse(latin(input));
    if (keep == null || keep < 0 || keep > line['quantity']) {
      ScaffoldMessenger.of(context)
          .showSnackBar(const SnackBar(content: Text('تعداد معتبر نیست')));
      return null;
    }
    if (keep == line['quantity']) continue;
    final alternative = await showDialog<int>(
        context: context,
        builder: (c) => SimpleDialog(
                title: const Text('جایگزین برای تعداد کسری'),
                children: [
                  SimpleDialogOption(
                      onPressed: () => Navigator.pop(c, 0),
                      child: const Text('بدون جایگزین')),
                  for (final p in shop['products'])
                    if (p['active'] &&
                        (!p['made_to_order'] ||
                            shop['fulfillment']?['preorder'] == true) &&
                        p['id'] != line['product_id'] &&
                        p['price'] <= line['price'])
                      SimpleDialogOption(
                          onPressed: () => Navigator.pop(c, p['id']),
                          child: Text('${p["name"]} • ${money(p["price"])}'))
                ]));
    if (alternative == null) return null;
    changes.add({
      'line': line['line'],
      'keep': keep,
      if (alternative != 0) 'substitute': alternative
    });
  }
  if (changes.isEmpty && context.mounted)
    ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('تعداد هیچ قلمی تغییر نکرده است')));
  return changes.isEmpty ? null : {'changes': changes, 'reason': reason};
}

class AmendmentCard extends StatefulWidget {
  const AmendmentCard(
      {super.key,
      required this.row,
      required this.busy,
      required this.seller,
      required this.send});
  final Json row;
  final bool busy, seller;
  final Future<void> Function(String, Json) send;
  @override
  State<AmendmentCard> createState() => _AmendmentState();
}

class _AmendmentState extends State<AmendmentCard> {
  final removed = <int>{};
  Timer? timer;
  @override
  void initState() {
    super.initState();
    timer = Timer.periodic(const Duration(seconds: 1), (_) {
      if (mounted) setState(() {});
    });
  }

  @override
  void dispose() {
    timer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final proposal = widget.row['amendment'];
    final left = DateTime.parse(proposal['expires'])
        .difference(DateTime.now())
        .inSeconds;
    final changes = {for (final c in proposal['proposed']) c['line']: c};
    int total = 0;
    final rows = <Widget>[];
    int count = 0;
    for (final item in proposal['original']) {
      final change = changes[item['line']];
      final int keep = change?['keep'] ?? item['quantity'];
      count += keep;
      total += keep * (item['price'] as int);
      rows.add(Text('${item["name"]} × ${fa(keep)} • ${money(item["price"])}'));
      final alt = change?['substitute'];
      if (alt == null) continue;
      final selected = !removed.contains(item['line']);
      if (selected) {
        count += alt['quantity'] as int;
        total += (alt['quantity'] as int) * (alt['price'] as int);
      }
      rows.add(CheckboxListTile(
          value: selected,
          onChanged: widget.seller || widget.busy || left <= 0
              ? null
              : (v) => setState(() {
                    if (v == true) {
                      removed.remove(item['line']);
                    } else {
                      removed.add(item['line']);
                    }
                  }),
          title: Text(
              'جایگزین: ${alt["name"]} × ${fa(alt["quantity"])} • ${money(alt["price"])}'),
          subtitle:
              Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            for (final field in ['ingredients', 'allergens'])
              Builder(builder: (context) {
                final label =
                    field == 'ingredients' ? 'ترکیبات' : 'مواد حساسیت‌زا';
                final String before = item[field] ?? '';
                final String after = alt[field] ?? '';
                return Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      if (before != after)
                        Text('تغییر در $label',
                            style:
                                const TextStyle(fontWeight: FontWeight.bold)),
                      Text(
                          '$label قبلی • ${before.isEmpty ? "ثبت نشده" : before}'),
                      Text(
                          '$label جایگزین • ${after.isEmpty ? "ثبت نشده" : after}')
                    ]);
              })
          ])));
    }
    final fee = widget.row['fee'] as int;
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text('اصلاح به علت کسری • ${proposal["reason"]}'),
      Text(left <= 0 ? 'مهلت پایان یافت' : '${fa(left)} ثانیه تا لغو خودکار'),
      ...rows,
      Text(count == 0
          ? 'همه اقلام حذف می‌شود و سفارش لغو خواهد شد'
          : 'مبلغ جدید با کرایه: ${money(total + fee)}'),
      if (!widget.seller && !widget.busy && left > 0)
        Wrap(children: [
          FilledButton(
              onPressed: () =>
                  widget.send('accept_change', {'removed': removed.toList()}),
              child: Text(count == 0 ? 'تأیید لغو' : 'پذیرش تغییرات')),
          TextButton(
              onPressed: () => widget.send('reject_change', {}),
              child: const Text('رد و لغو سفارش'))
        ])
    ]);
  }
}
