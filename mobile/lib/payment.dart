import 'package:material_ui/material_ui.dart';
import 'api.dart';
import 'ui.dart';

class PaymentPanel extends StatelessWidget {
  const PaymentPanel(
      {required this.row,
      required this.seller,
      required this.busy,
      required this.send,
      super.key});
  final Json row;
  final bool seller, busy;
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

  Future<void> dispute(BuildContext context) async {
    final reason = await choice(context, 'علت اعتراض', {
      'amount': 'مغایرت مبلغ',
      'duplicate': 'پرداخت تکراری',
      'other': 'سایر موارد'
    });
    if (!context.mounted || reason == null) return;
    final details = await ask(context, 'شرح اعتراض',
        hint: 'اطلاعات بانکی را وارد نکنید', numeric: false);
    if (details != null && details.isNotEmpty)
      await send('dispute', {'reason': reason, 'explanation': details});
  }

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
      if (receipt['amount'] != row['total'])
        const Text('مبلغ با مبلغ سفارش متفاوت است'),
      if (receipt['disputed'])
        Text(receipt['resolution'] ?? 'اعتراض در انتظار بررسی')
      else ...[
        Text(receipt['confirmed']
            ? 'تأیید شده توسط مشتری'
            : 'گزارش دریافت وجه • بدون تأیید مشتری'),
        if (!seller)
          Wrap(children: [
            if (!receipt['confirmed'])
              TextButton(
                  onPressed: busy ? null : () => send('confirm', {}),
                  child: const Text('تأیید مبلغ')),
            TextButton(
                onPressed: busy ? null : () => dispute(context),
                child: const Text('اعتراض به رسید'))
          ])
      ]
    ]);
  }
}
