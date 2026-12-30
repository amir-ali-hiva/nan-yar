import 'package:material_ui/material_ui.dart';
import 'api.dart';
import 'ui.dart';

class ReviewSummary extends StatelessWidget {
  const ReviewSummary(
      {super.key,
      this.more,
      required this.data,
      required this.manage,
      required this.feedback});
  final VoidCallback? more;
  final bool manage;
  final Future<void> Function(int, String, Json)? feedback;
  Future<void> act(BuildContext context, Json review, String action) async {
    if (action == 'delete_reply') {
      final ok = await showDialog<bool>(
          context: context,
          builder: (c) => AlertDialog(
                  title: const Text(
                      'با حذف پاسخ دیگر امکان پاسخ مجدد وجود ندارد.'),
                  actions: [
                    TextButton(
                        onPressed: () => Navigator.pop(c, false),
                        child: const Text('انصراف')),
                    FilledButton(
                        onPressed: () => Navigator.pop(c, true),
                        child: const Text('حذف'))
                  ]));
      if (ok == true) await feedback!(review['id'], action, {});
      return;
    }
    final reply = action == 'reply';
    final value = await ask(context, reply ? 'پاسخ رسمی فروشنده' : 'علت گزارش',
        numeric: false, initial: reply ? (review['reply']?['text'] ?? '') : '');
    if (value != null && value.isNotEmpty)
      await feedback!(
          review['id'], action, {(reply ? 'text' : 'reason'): value});
  }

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
                  subtitle: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        if (r['previous'] == true) const Text('مدیریت قبلی'),
                        Text(labels['badge_${r["badge"]}'] ?? ''),
                        Text(r['text']),
                        if (r['edited']) Text('ویرایش ${when(r["updated"])}'),
                        if (r['reply'] != null)
                          Text(
                              'پاسخ فروشنده • ${r["reply"]["text"]} ${r["reply"]["edited"] ? "(ویرایش‌شده)" : ""}'),
                        if (feedback != null)
                          Wrap(children: [
                            TextButton(
                                onPressed: () => act(context, r, 'report'),
                                child: const Text('گزارش نظر')),
                            if (r['reply'] != null)
                              TextButton(
                                  onPressed: () =>
                                      act(context, r, 'report_reply'),
                                  child: const Text('گزارش پاسخ')),
                            if (manage && r['previous'] != true)
                              TextButton(
                                  onPressed: () => act(context, r, 'reply'),
                                  child: Text(r['reply'] == null
                                      ? 'پاسخ رسمی'
                                      : 'ویرایش پاسخ')),
                            if (manage &&
                                r['previous'] != true &&
                                r['reply'] != null)
                              TextButton(
                                  onPressed: () =>
                                      act(context, r, 'delete_reply'),
                                  child: const Text('حذف پاسخ'))
                          ])
                      ])),
            if (data['has_more'] == true)
              TextButton(onPressed: more, child: const Text('نظرهای پیشین'))
          ]);
}

class ReviewForm extends StatelessWidget {
  const ReviewForm(
      {super.key,
      required this.order,
      required this.post,
      required this.challenge,
      required this.remove});
  final Future<void> Function(int, Json) challenge;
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
        if (order['state'] == 'completed' && line['delivered'] != 0)
          line['product_id']: line['name']
    };
    return ExpansionTile(title: const Text('امتیاز و نظر'), children: [
      for (final entry in subjects.entries)
        Builder(builder: (c) {
          final r =
              reviews.where((v) => v['product_id'] == entry.key).firstOrNull;
          if (r?['withdrawn'] == true) return const SizedBox.shrink();
          return Column(children: [
            ListTile(
                title: Text(entry.value),
                subtitle: Text(r == null
                    ? 'ثبت ارزیابی'
                    : '★ ${fa(r["stars"])} • ${r["published"] ? "ثبت شد" : "متن در انتظار بررسی"}'),
                onTap: r != null &&
                        (r['invalid'] == true ||
                            r['revisions'] >= r['edit_limit'])
                    ? null
                    : () => edit(c, entry.key, entry.value, r),
                trailing: r == null
                    ? null
                    : IconButton(
                        tooltip: 'حذف ارزیابی',
                        icon: const Icon(Icons.delete_outline),
                        onPressed: () => withdraw(c, r['id']))),
            for (final decision in r?['decisions'] ?? []) ...[
              Text('علت رد • ${decision["reason"]}'),
              if (decision['outcome'] != null)
                Text(decision['outcome'] == ''
                    ? 'اعتراض در انتظار بررسی'
                    : 'نتیجه • ${decision["final_reason"]}'),
              Wrap(children: [
                for (final a in [
                  if (decision['can_appeal']) 'appeal',
                  if (decision['can_correct']) 'correct'
                ])
                  TextButton(
                      onPressed: () async {
                        final text = await ask(
                            c,
                            a == 'appeal'
                                ? 'شرح اعتراض'
                                : 'اصلاح متن بدون تغییر امتیاز',
                            numeric: false,
                            initial: a == 'correct' ? r!['text'] : '');
                        if (text != null && text.trim().isNotEmpty)
                          await challenge(
                              decision['id'], {'action': a, 'text': text});
                      },
                      child: Text(a == 'appeal' ? 'اعتراض' : 'اصلاح متن'))
              ])
            ]
          ]);
        }),
      if (reviews.where((r) => !r['withdrawn']).length > 1)
        TextButton(
            onPressed: () => withdraw(context, null),
            child: const Text('حذف همه ارزیابی‌ها'))
    ]);
  }
}
