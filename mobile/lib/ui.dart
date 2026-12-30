import 'package:material_ui/material_ui.dart';
import 'package:shamsi_date/shamsi_date.dart';

String latin(String input) => input.replaceAllMapped(
    RegExp('[۰-۹٠-٩]'), (m) => (m[0]!.codeUnitAt(0) % 16).toString());

String fa(Object? text) => text
    .toString()
    .replaceAllMapped(RegExp('[0-9]'), (m) => '۰۱۲۳۴۵۶۷۸۹'[int.parse(m[0]!)]);

String money(int price) {
  final value = price
      .toString()
      .replaceAllMapped(RegExp(r'(\d)(?=(\d{3})+$)'), (m) => '${m[1]}٬');
  return '${fa(value)} تومان';
}

String when(String stamp) {
  final t = DateTime.parse(stamp).toUtc().add(const Duration(minutes: 210));
  final j = Jalali.fromDateTime(t);
  return fa(
      '${j.day} ${j.formatter.mN} ${j.year}  ·  ${t.hour.toString().padLeft(2, "0")}:${t.minute.toString().padLeft(2, "0")}');
}

const labels = {
  'review_published': 'نظر تازه منتشر شد',
  'moderated': 'نتیجه بررسی نظر در سفارش ثبت شد',
  'moderation_result': 'نتیجه اعتراض به بررسی نظر',
  'production_risk': 'احتمال تأخیر در آماده‌سازی سفارش',
  'delay_cancelled': 'لغو به علت تأخیر فروشنده',
  'timing_proposed': 'پیشنهاد زمان جدید',
  'time_accepted': 'زمان جدید پذیرفته شد',
  'delay_cancel': 'لغو با مسئولیت فروشنده به علت تأخیر',
  'accept_time': 'پذیرش زمان جدید',
  'decline_time': 'رد زمان و لغو سفارش',
  'arrival_update': 'اعلام تأخیر پیک',
  'request_refund': 'درخواست بازپرداخت',
  'finance_requested': 'در انتظار پاسخ فروشنده',
  'finance_offered': 'در انتظار موافقت مشتری',
  'accept_refund': 'درخواست بازپرداخت پذیرفته شد',
  'offer_refund': 'پیشنهاد مبلغ کمتر',
  'accept_offer': 'پیشنهاد فروشنده پذیرفته شد',
  'refund_review': 'ارجاع بازپرداخت به پشتیبانی',
  'refund_reviewed': 'نتیجه بررسی بازپرداخت',
  'pickup_reminder': 'زمان مراجعه نزدیک است',
  'work_reminder': 'زمان شروع پخت نزدیک است',
  'work_unconfirmed': 'شروع پخت تأیید نشده است؛ احتمال تأخیر وجود دارد',
  'access_granted': 'پشتیبانی دسترسی موقت به اطلاعات سفارش را تأیید کرد',
  'change_pickup': 'پیشنهاد محل دریافت جدید طبق تنظیمات',
  'accept_pickup': 'پذیرش محل جدید',
  'decline_pickup': 'حفظ محل قبلی',
  'amend': 'پیشنهاد اصلاح سفارش',
  'amend_reminder': 'یادآوری اصلاح سفارش',
  'amend_accepted': 'پیشنهاد اصلاح پذیرفته شد',
  'stock_shortfall': 'لغو به علت کسری فروشنده',
  'courier_extended': 'تمدید دسترسی پیک',
  'start_work': 'آغاز پخت',
  'end_work': 'اتمام پخت',
  'badge_purchase': 'خرید تأییدشده',
  'badge_collection': 'دریافت نان تأییدشده',
  'badge_partial': 'تحویل ناقص',
  'badge_bakery_cancelled': 'لغو توسط نانوایی',
  'badge_not_delivered': 'عدم تحویل تأییدشده',
  'reply': 'پاسخ فروشنده به نظر شما',
  'complaint_resolved': 'پاسخ پشتیبانی به شکایت',
  'finance_approved': 'اصلاح تأیید شد',
  'finance_seller': 'در انتظار بررسی فروشنده',
  'finance_customer': 'در انتظار بررسی مشتری',
  'finance_support': 'ارجاع به پشتیبانی',
  'finance_rejected': 'درخواست رد شد',
  'finance_pending': 'در انتظار بازپرداخت',
  'finance_reported': 'در انتظار تأیید مشتری',
  'finance_confirmed': 'بازپرداخت تأیید شد',
  'finance_disputed': 'اعتراض ثبت شد',
  'refund': 'ثبت بازپرداخت',
  'report_refund': 'گزارش بازپرداخت',
  'confirm_refund': 'تأیید بازپرداخت',
  'dispute_refund': 'اعتراض به بازپرداخت',
  'correct': 'درخواست اصلاح رسید',
  'corrected': 'اصلاح رسید تأیید شد',
  'correction_reminder': 'یادآوری اصلاح رسید',
  'correction_review': 'ارجاع اصلاح به پشتیبانی',
  'correction_rejected': 'رد اصلاح رسید',
  'approve_correction': 'تأیید درخواست اصلاح',
  'reject_correction': 'رد درخواست اصلاح',
  'dispute_adjustment': 'اعتراض به اصلاح رسید',
  'approve_cancel': 'پذیرش لغو',
  'deny_cancel': 'رد لغو',
  'cancel_denied': 'درخواست لغو رد شد',
  'cancel_requested': 'درخواست لغو',
  'cancel_timeout': 'مهلت پاسخ به لغو گذشت',
  'quality_issue': 'مهلت تازگی گذشته است',
  'stock_reminder': 'موجودی سفارش لغوشده را بررسی کنید',
  'late_cancel': 'لغو دیرهنگام',
  'moved': 'زمان نوبت تغییر کرد',
  'unconfirmed': 'گزارش تحویل بدون کد',
  'confirm_delivery': 'تأیید دریافت سفارش',
  'dispute_delivery': 'اعتراض به تحویل',
  'disputed_delivery': 'اعتراض تحویل در حال بررسی',
  'not_delivered': 'عدم تحویل تأیید شد',
  'dispatch': 'ثبت ارسال',
  'dispatched': 'در مسیر',
  'collect': 'ثبت دریافت وجه',
  'confirm': 'تأیید پرداخت',
  'dispute': 'اعتراض مالی',
  'reserved': 'رزرو شده',
  'pending': 'منتظر فروشنده',
  'preparing': 'در حال آماده‌سازی',
  'accepted': 'پذیرفته شده',
  'ready': 'آماده دریافت',
  'cancelled': 'لغو شده',
  'completed': 'تحویل شد',
  'expired': 'منقضی شده',
  'arrived': 'حضور تأیید شد',
  'rejected': 'رد شده',
  'report_absence': 'ثبت گزارش غیبت',
  'reported': 'غیبت گزارش شده',
  'referred': 'ارجاع غیبت به پشتیبانی',
  'appeal': 'اعتراض به گزارش',
  'appealed': 'اعتراض در انتظار بررسی',
  'excused': 'اعتراض پذیرفته شد',
  'no_show': 'غیبت تأیید شد',
  'bakery_cancelled': 'لغو توسط نانوایی',
  'shortfall': 'ثبت کسری تحویل',
  'unresolved': 'نیازمند بررسی',
  'accept': 'پذیرش',
  'reject': 'رد سفارش',
  'prepare': 'شروع آماده‌سازی',
  'deliver': 'تأیید تحویل',
  'checkin': 'ثبت حضور',
  'complete': 'تحویل نان',
  'cancel': 'لغو',
  'move': 'تغییر نوبت'
};
const sellerActions = {
  'dispatched': ['deliver', 'unconfirmed'],
  'reserved': ['checkin'],
  'arrived': ['complete', 'shortfall'],
  'unresolved': ['report_absence'],
  'pending': ['accept', 'reject'],
  'accepted': ['prepare'],
  'preparing': ['ready'],
  'ready': ['deliver', 'unconfirmed']
};

class ServiceBanner extends StatelessWidget {
  const ServiceBanner(
      {super.key,
      required this.market,
      required this.active,
      required this.onTap});
  final bool market, active;
  final VoidCallback onTap;
  @override
  Widget build(BuildContext context) {
    final ink = active ? const Color(0xffFFF5E2) : const Color(0xff603813);
    return Expanded(
        child: Material(
            color: active ? const Color(0xff703812) : const Color(0xffF7DBA3),
            borderRadius: BorderRadius.circular(22),
            clipBehavior: Clip.antiAlias,
            child: InkWell(
                onTap: onTap,
                child: Padding(
                    padding: const EdgeInsets.all(14),
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(children: [
                            Icon(
                                market
                                    ? Icons.storefront_outlined
                                    : Icons.calendar_month_outlined,
                                color: ink,
                                size: 30),
                            const Spacer(),
                            if (active)
                              Icon(Icons.check_circle, color: ink, size: 18)
                          ]),
                          const SizedBox(height: 16),
                          Text(market ? 'خرید نان' : 'نوبت نان',
                              style: TextStyle(
                                  color: ink,
                                  fontWeight: FontWeight.w800,
                                  fontSize: 19)),
                          Text(market ? 'آزاد و خانگی' : 'دولتی',
                              style: TextStyle(color: ink))
                        ])))));
  }
}

Future<String?> ask(BuildContext context, String title,
    {String hint = '', bool numeric = true, String initial = ''}) async {
  String value = initial;
  return showDialog<String>(
      context: context,
      builder: (c) => AlertDialog(
              title: Text(title),
              content: TextFormField(
                  initialValue: initial,
                  autofocus: true,
                  onChanged: (s) => value = s,
                  keyboardType:
                      numeric ? TextInputType.number : TextInputType.text,
                  decoration: InputDecoration(helperText: hint)),
              actions: [
                TextButton(
                    onPressed: () => Navigator.pop(c),
                    child: const Text("انصراف")),
                FilledButton(
                    onPressed: () => Navigator.pop(c, value.trim()),
                    child: const Text("تأیید"))
              ]));
}
