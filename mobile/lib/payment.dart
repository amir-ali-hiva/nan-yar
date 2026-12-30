import 'package:material_ui/material_ui.dart';
import 'api.dart';
import 'ui.dart';
import 'package:uuid/uuid.dart';

class PaymentPanel extends StatelessWidget {
  const PaymentPanel(
      {required this.row,
      required this.seller,
      required this.busy,
      required this.manager,
      required this.send,
      super.key});
  final Json row;
  final bool seller, busy, manager;
  final Future<void> Function(String, Json) send;
  static const methods = {
    'cash': 'نقدی',
    'pos': 'کارت‌خوان',
    'transfer': 'کارت‌به‌کارت'
  };
  Future<String?> choice(
          BuildContext context, String title, Map<String, String> values) =>
      showDialog<String>(
          context: context,
          builder: (c) => SimpleDialog(title: Text(title), children: [
                for (final pair in values.entries)
                  SimpleDialogOption(
                      onPressed: () => Navigator.pop(c, pair.key),
                      child: Text(pair.value))
              ]));
  Future<void> collect(BuildContext context) async {
    final method = await choice(context, 'روش دریافت وجه', methods);
    if (!context.mounted || method == null) return;
    final input = await ask(context, 'مبلغ دریافت‌شده',
        initial: row['total'].toString(),
        hint: 'به تومان • فقط پس از دریافت وجه ثبت کنید');
    if (input == null || !context.mounted) return;
    final amount = int.tryParse(latin(input));
    if (amount == null || amount < 1) {
      ScaffoldMessenger.of(context)
          .showSnackBar(const SnackBar(content: Text('مبلغ معتبر وارد کنید')));
      return;
    }
    await send('collect', {'method': method, 'amount': amount});
  }

  Future<void> dispute(BuildContext context, [int? adjustment]) async {
    final reason = await choice(context, 'علت اعتراض', {
      'amount': 'مغایرت مبلغ',
      'duplicate': 'پرداخت تکراری',
      'other': 'سایر موارد'
    });
    if (!context.mounted || reason == null) return;
    final details = await ask(context, 'شرح اعتراض',
        hint: 'اطلاعات بانکی را وارد نکنید', numeric: false);
    if (details != null && details.isNotEmpty)
      await send(adjustment == null ? 'dispute' : 'dispute_adjustment', {
        'reason': reason,
        'explanation': details,
        if (adjustment != null) 'id': adjustment
      });
  }

  Future<void> propose(BuildContext context, bool refund) async {
    final input = await ask(
        context,
        refund
            ? (seller ? 'بازپرداخت توافق‌شده' : 'درخواست بازپرداخت')
            : 'مبلغ صحیح کل رسید',
        hint: 'تومان');
    if (input == null || !context.mounted) return;
    final amount = int.tryParse(latin(input));
    if (amount == null || amount < (refund ? 1 : 0)) {
      ScaffoldMessenger.of(context)
          .showSnackBar(const SnackBar(content: Text('مبلغ معتبر نیست')));
      return;
    }
    final reason = await ask(context, 'علت',
        numeric: false, hint: 'اطلاعات بانکی را وارد نکنید');
    if (reason == null || reason.isEmpty) return;
    await send(refund ? (seller ? 'refund' : 'request_refund') : 'correct', {
      'amount': amount,
      'reason': reason,
      if (refund) 'request_id': const Uuid().v4()
    });
  }

  Future<void> counteroffer(BuildContext context, Json refund) async {
    final input = await ask(context, 'پیشنهاد مبلغ کمتر', hint: 'تومان');
    if (input == null || !context.mounted) return;
    final amount = int.tryParse(latin(input));
    if (amount == null || amount <= 0 || amount >= refund['requested']) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text('مبلغ باید مثبت و کمتر از درخواست باشد')));
      return;
    }
    await send('offer_refund', {'id': refund['id'], 'amount': amount});
  }

  Future<void> escalate(BuildContext context, int id) async {
    final reason = await ask(context, 'علت ارجاع به پشتیبانی',
        numeric: false, hint: 'اطلاعات بانکی را وارد نکنید');
    if (reason != null && reason.trim().isNotEmpty)
      await send('escalate_refund', {'id': id, 'reason': reason});
  }

  Widget action(BuildContext context, String key, String text, int id) =>
      TextButton(
          onPressed: busy
              ? null
              : () async {
                  final ok = await showDialog<bool>(
                      context: context,
                      builder: (c) => AlertDialog(title: Text(text), actions: [
                            TextButton(
                                onPressed: () => Navigator.pop(c, false),
                                child: const Text('بازگشت')),
                            FilledButton(
                                onPressed: () => Navigator.pop(c, true),
                                child: const Text('تأیید'))
                          ]));
                  if (ok == true) await send(key, {'id': id});
                },
          child: Text(text));

  @override
  Widget build(BuildContext context) {
    final Json? receipt = row['receipt'];
    if (receipt == null)
      return seller
          ? TextButton(
              onPressed: busy ? null : () => collect(context),
              child: const Text('ثبت دریافت وجه'))
          : const Text('دریافت وجه ثبت نشده است');
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      const Divider(),
      Text('رسید ${methods[receipt["method"]]} • ${money(receipt["amount"])}'),
      Text(when(receipt['issued'])),
      if (receipt['corrections'].isNotEmpty)
        Text('رسید اولیه: ${money(receipt["original"])}'),
      for (final c in receipt['corrections']) ...[
        if (c['courier_request'] == true) const Text('درخواست اصلاح پیک'),
        Text('${money(c["before"])} ← ${money(c["amount"])} • ${c["reason"]}'),
        Text(labels['finance_${c["status"]}'] ?? 'در انتظار بررسی'),
        if (c['issued'] != null) Text(when(c['issued'])),
        if ((!seller && c['status'] == 'customer') ||
            (manager && c['status'] == 'seller'))
          Wrap(children: [
            action(context, 'approve_correction', 'تأیید اصلاح', c['id']),
            action(context, 'reject_correction', 'رد اصلاح', c['id'])
          ]),
        if (!seller && c['adjustment'] != null && !c['disputed'])
          TextButton(
              onPressed: busy ? null : () => dispute(context, c['adjustment']),
              child: const Text('اعتراض به بخش اصلاح‌شده')),
      ],
      if (!seller)
        TextButton(
            onPressed: busy ? null : () => propose(context, true),
            child: const Text('درخواست بازپرداخت')),
      for (final r in receipt['refunds']) ...[
        Text(
            'بازپرداخت خارج از برنامه • ${money(r["amount"])} • ${r["reason"]}'),
        Text(labels['finance_${r["status"]}'] ?? 'در انتظار بررسی'),
        if (r['requested'] != null)
          Text('درخواست اولیه • ${money(r["requested"])}'),
        if (r['offered'] != null)
          Text('پیشنهاد فروشنده • ${money(r["offered"])}'),
        for (final decision in r['decisions'] ?? [])
          Text('نتیجه پشتیبانی • $decision'),
        if (r['review'] == true)
          const Text('در حال بررسی پشتیبانی')
        else ...[
          if (r['respond_by'] != null && (r['decisions'] ?? []).isEmpty)
            Text('مهلت پاسخ فروشنده • ${when(r["respond_by"])}'),
          if (manager && r['status'] == 'requested')
            Wrap(children: [
              action(
                  context, 'accept_refund', 'پذیرش درخواست بازپرداخت', r['id']),
              TextButton(
                  onPressed: busy ? null : () => counteroffer(context, r),
                  child: const Text('پیشنهاد مبلغ کمتر'))
            ]),
          if (!seller && r['status'] == 'offered')
            action(context, 'accept_offer',
                'پذیرش پیشنهاد ${money(r["offered"])}', r['id']),
          if ((manager || !seller) && r['status'] != 'confirmed')
            TextButton(
                onPressed: busy ? null : () => escalate(context, r['id']),
                child: const Text('ارجاع اختلاف به پشتیبانی')),
          if (manager && r['status'] == 'pending')
            action(context, 'report_refund', 'وجه را بازگرداندم', r['id']),
          if (!seller && ['reported', 'disputed'].contains(r['status']))
            Wrap(children: [
              action(context, 'confirm_refund', 'وجه را دریافت کردم', r['id']),
              action(context, 'dispute_refund', 'اعتراض به بازپرداخت', r['id'])
            ])
        ]
      ],
      if (seller)
        Wrap(children: [
          if (!receipt['corrections'].any(
              (c) => ['seller', 'customer', 'support'].contains(c['status'])))
            TextButton(
                onPressed: busy ? null : () => propose(context, false),
                child: const Text('درخواست اصلاح رسید')),
          if (manager)
            TextButton(
                onPressed: busy ? null : () => propose(context, true),
                child: const Text('ثبت بازپرداخت توافق‌شده'))
        ]),
      if (receipt['amount'] != row['total'])
        const Text('مبلغ با مبلغ سفارش متفاوت است'),
      if (receipt['disputed'])
        Text(receipt['resolution'] ?? 'اعتراض در انتظار بررسی')
      else ...[
        Text((receipt['original_confirmed'] ?? receipt['confirmed'])
            ? 'رسید اولیه تأیید شده توسط مشتری'
            : 'گزارش دریافت وجه • بدون تأیید مشتری'),
        if (!seller)
          Wrap(children: [
            if (!receipt['confirmed'] &&
                !receipt['corrections'].any((c) => c['adjustment'] != null))
              TextButton(
                  onPressed: busy ? null : () => send('confirm', {}),
                  child: const Text('تأیید مبلغ')),
            TextButton(
                onPressed: busy ? null : () => dispute(context),
                child: const Text('اعتراض به رسید اولیه'))
          ])
      ]
    ]);
  }
}

Future<void> showSellerReport(BuildContext context, Json data) =>
    showDialog<void>(
        context: context,
        builder: (c) => AlertDialog(
                title: const Text('عملکرد و وصول وجه'),
                content: SingleChildScrollView(
                    child: Column(
                        mainAxisSize: MainAxisSize.min,
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                      const Text(
                          'گزارش دستی به تومان است و تأیید بانکی محسوب نمی‌شود.'),
                      for (final key in ['current', 'previous'])
                        if (data[key] != null) ...[
                          const Divider(),
                          Text(
                              key == 'current'
                                  ? 'مدیریت فعلی'
                                  : 'مجموع دوره‌های پیشین',
                              style: Theme.of(c).textTheme.titleMedium),
                          for (final metric in {
                            'orders': 'کل سفارش‌ها و نوبت‌ها',
                            'completed': 'تکمیل‌شده',
                            'expired': 'منقضی',
                            'shortfalls': 'کسری',
                            'quality': 'هشدار کیفیت',
                            'delays': 'تأخیرها',
                            'missed_cancel': 'بی‌پاسخی به درخواست لغو',
                            'outstanding_stock': 'تسویه‌نشده موجودی',
                            'unconfirmed_starts': 'هشدار شروع تولید'
                          }.entries)
                            Text(
                                '${metric.value} • ${fa(data[key][metric.key])}'),
                          Text('مبلغ تکمیل‌شده • ${money(data[key]["sales"])}'),
                          for (final metric in {
                            'reported': 'وصول گزارش‌شده',
                            'confirmed': 'تأییدشده',
                            'unconfirmed': 'بدون تأیید',
                            'disputed': 'مورد اعتراض',
                            'review': 'در بررسی پشتیبانی',
                            'pending_correction': 'از کل، در انتظار اصلاح',
                            'refunded': 'بازپرداخت تأییدشده'
                          }.entries)
                            Text(
                                '${metric.value} • ${money(data[key]["collections"][metric.key])}'),
                          if (key == 'current')
                            for (final e
                                in (data[key]['collectors'] as Map).entries)
                              Text(
                                  '${e.key.startsWith("courier-") ? "پیک" : "همکار"} شماره ${fa(e.key.split("-").last)} • ${money(e.value["reported"])}'),
                        ]
                    ])),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(c),
                      child: const Text('بستن'))
                ]));
