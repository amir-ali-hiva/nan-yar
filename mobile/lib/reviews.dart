import 'package:material_ui/material_ui.dart';
import 'api.dart';
import 'ui.dart';

class ReviewSummary extends StatelessWidget {
  const ReviewSummary({super.key, required this.data});
  final Json data;
  String score(String key) {
    final entry = data[key];
    final avg = entry['average'];
    return '${avg == null ? "امتیاز ناکافی" : fa(avg)} (${fa(entry["count"])})';
  }

  @override
  Widget build(BuildContext context) => ExpansionTile(
          tilePadding: EdgeInsets.zero,
          title: Text('کیفیت • ${score("quality")}'),
          subtitle: Text('خدمات • ${score("service")}'),
          children: [
            if (data['comments'].isEmpty) const Text('نظری منتشر نشده است.'),
            for (final r in data['comments'])
              ListTile(
                  title:
                      Text('${r["name"]} • ${r["item"]} • ★ ${fa(r["stars"])}'),
                  subtitle:
                      Text('${r["text"]}${r["edited"] ? " (ویرایش‌شده)" : ""}'))
          ]);
}

class ReviewForm extends StatelessWidget {
  const ReviewForm(
      {super.key,
      required this.order,
      required this.post,
      required this.remove});
  final Json order;
  final Future<void> Function(Json) post;
  final Future<void> Function(int?) remove;
  Future<void> edit(
      BuildContext context, int? product, String subject, Json? review) async {
    int stars = review?['stars'] ?? 0;
    bool named = (review?['display_name'] ?? '') != '';
    String message = review?['text'] ?? '';
    final ok = await showDialog<bool>(
        context: context,
        builder: (c) => StatefulBuilder(
            builder: (c, update) => AlertDialog(
                    title: Text(subject),
                    scrollable: true,
                    content: Column(mainAxisSize: MainAxisSize.min, children: [
                      Wrap(children: [
                        for (int i = 1; i <= 5; i++)
                          IconButton(
                              tooltip: '${fa(i)} ستاره',
                              icon: Icon(
                                  i <= stars ? Icons.star : Icons.star_border,
                                  color: const Color(0xffbf781d)),
                              onPressed: () => update(() => stars = i))
                      ]),
                      TextFormField(
                          initialValue: message,
                          maxLength: 500,
                          maxLines: 3,
                          decoration:
                              const InputDecoration(labelText: 'نظر اختیاری'),
                          onChanged: (v) => message = v),
                      CheckboxListTile(
                          value: named,
                          title: const Text('نمایش نام کوچک'),
                          onChanged: (v) => update(() => named = v!))
                    ]),
                    actions: [
                      TextButton(
                          onPressed: () => Navigator.pop(c),
                          child: const Text('انصراف')),
                      FilledButton(
                          onPressed:
                              stars == 0 ? null : () => Navigator.pop(c, true),
                          child: const Text('ثبت'))
                    ])));
    if (ok == true)
      await post({
        'stars': stars,
        'product': product,
        'text': message,
        'named': named
      });
  }

  Future<void> withdraw(BuildContext context, int? id) async {
    final ok = await showDialog<bool>(
        context: context,
        builder: (c) => AlertDialog(
                title:
                    Text(id == null ? 'حذف همه ارزیابی‌ها؟' : 'حذف ارزیابی؟'),
                content: const Text('ثبت مجدد ارزیابی حذف‌شده ممکن نیست.'),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(c),
                      child: const Text('بازگشت')),
                  FilledButton(
                      onPressed: () => Navigator.pop(c, true),
                      child: const Text('حذف'))
                ]));
    if (ok == true) await remove(id);
  }

  @override
  Widget build(BuildContext context) {
    final reviews = (order['reviews'] as List).cast<Json>();
    final subjects = <int?, String>{
      null: 'خدمات فروشنده',
      for (final line in order['items'])
        if (line['delivered'] != 0) line['product_id']: line['name']
    };
    return ExpansionTile(title: const Text('امتیاز و نظر'), children: [
      for (final entry in subjects.entries)
        Builder(builder: (c) {
          final r =
              reviews.where((v) => v['product_id'] == entry.key).firstOrNull;
          if (r?['withdrawn'] == true) return const SizedBox.shrink();
          return ListTile(
              title: Text(entry.value),
              subtitle: Text(r == null
                  ? 'ثبت ارزیابی'
                  : '★ ${fa(r["stars"])} • ${r["published"] ? "ثبت شد" : "متن در انتظار بررسی"}'),
              onTap: r != null && r['revisions'] >= 2
                  ? null
                  : () => edit(c, entry.key, entry.value, r),
              trailing: r == null
                  ? null
                  : IconButton(
                      tooltip: 'حذف ارزیابی',
                      icon: const Icon(Icons.delete_outline),
                      onPressed: () => withdraw(c, r['id'])));
        }),
      if (reviews.where((r) => !r['withdrawn']).length > 1)
        TextButton(
            onPressed: () => withdraw(context, null),
            child: const Text('حذف همه ارزیابی‌ها'))
    ]);
  }
}
