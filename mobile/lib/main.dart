import 'dart:async';
import 'package:material_ui/material_ui.dart';

import 'package:qr_flutter/qr_flutter.dart';
import 'checkout.dart';
import 'capacity.dart';
import 'nearby.dart';
import 'amendment.dart';
import 'api.dart';
import 'ui.dart';
import 'seller.dart';
import 'staff.dart';
import 'payment.dart';
import 'reviews.dart';
import 'scan.dart';
import 'support.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

void main() => runApp(const NanYar());

class NanYar extends StatelessWidget {
  const NanYar({super.key, this.client});
  final Api? client;
  ThemeData theme(Brightness b) => ThemeData(
      useMaterial3: true,
      scaffoldBackgroundColor: b == Brightness.light
          ? const Color(0xfffff9ed)
          : const Color(0xff211914),
      colorScheme: ColorScheme.fromSeed(
          seedColor: const Color(0xff924910), brightness: b),
      inputDecorationTheme: InputDecorationTheme(
          filled: true,
          border: OutlineInputBorder(
              borderRadius: BorderRadius.circular(20),
              borderSide: BorderSide.none)));
  @override
  Widget build(BuildContext context) => MaterialApp(
      title: 'نان‌یار',
      debugShowCheckedModeBanner: false,
      theme: theme(Brightness.light),
      darkTheme: theme(Brightness.dark),
      locale: const Locale('fa'),
      supportedLocales: const [Locale('fa')],
      localizationsDelegates: GlobalMaterialLocalizations.delegates,
      home: Home(client: client));
}

class Home extends StatefulWidget {
  const Home({super.key, this.client});
  final Api? client;
  @override
  State<Home> createState() => _HomeState();
}

class _HomeState extends State<Home> with WidgetsBindingObserver {
  Timer? heartbeat;
  String? revision;
  bool checking = false;
  bool accessPending = false;

  Future<void> checkAccess() async {
    if (checking || hidden || api.token == null || revision == null) return;
    checking = true;
    final token = api.token;
    final previous = revision;
    String? current;
    try {
      current = (await api
          .call('auth/access')
          .timeout(const Duration(seconds: 5)))['revision'];
    } catch (_) {
      // A failed check invalidates the displayed snapshot.
    } finally {
      checking = false;
    }
    if (!mounted ||
        hidden ||
        previous != revision ||
        (api.token != null && api.token != token) ||
        (current == previous && (!accessPending || busy))) return;
    Navigator.of(context).popUntil((route) => route.isFirst);
    setState(() {
      accessPending = api.token != null;
      clearDetails();
      shops = [];
      if (api.token == null) {
        profile = null;
        counts.clear();
        slots.clear();
        uncertain = null;
        revision = null;
      }
    });
    if (api.token == null && widget.client == null)
      await storage.delete(key: sessionKey);
    if (!mounted || hidden) return;
    if (busy) {
      reload = true;
    } else {
      await refresh();
    }
  }

  bool hidden = false;
  bool reload = false;
  void clearDetails() {
    staff = null;
    addresses = [];
    businesses = [];
    history = [];
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (!mounted) return;
    if (state == AppLifecycleState.hidden ||
        state == AppLifecycleState.paused) {
      Navigator.of(context).popUntil((route) => route.isFirst);
      setState(() {
        hidden = true;
        accessPending = api.token != null;
        shops = [];
        clearDetails();
      });
    } else if (state == AppLifecycleState.resumed && hidden) {
      setState(() => hidden = false);
      if (busy) {
        reload = true;
      } else {
        refresh();
      }
    }
  }

  late final Api api = widget.client ?? Api();
  static const storage = FlutterSecureStorage();
  static const sessionKey = 'session-${Api.root}';
  final counts = <int, int>{}, slots = <int, int>{};
  late final checkout = CheckoutJournal(
    read: (key) => storage.read(key: key),
    write: (key, value) => storage.write(key: key, value: value),
    remove: (key) => storage.delete(key: key),
  );
  Json? uncertain;
  String get journalKey => 'checkout-${Api.root}-${profile!["phone"]}';
  List<Json> addresses = [];
  List<Json> shops = [], history = [], businesses = [];
  Json? profile, staff;
  Future<void> transfer(String action, int id, Json fields) => run(() async {
        if (action == 'start') {
          final phone = await ask(context, 'شماره مالک جدید');
          if (phone == null || phone.isEmpty) return;
          final proof =
              await api.call('auth/start', {'phone': profile!['phone']});
          if (!mounted) return;
          final code = await ask(
              context, 'کد مالک فعلی برای انتقال به ${fa(phone)}',
              hint: proof['local_code'] == null
                  ? 'پیامک را بررسی کنید'
                  : 'کد محیط آزمایشی: ${proof["local_code"]}');
          if (code == null) return;
          fields = {'code': latin(code), 'phone': phone};
        }
        await api.call('ownership', {'id': id, 'action': action, ...fields});
        await load();
      });
  Future<void> changeStaff(String action, int id, Json fields) => run(() async {
        await api.call('staff', {'action': action, 'id': id, ...fields});
        await load();
      });
  int? nearId;
  Json? get origin => nearId == null
      ? null
      : addresses.where((a) => a['id'] == nearId).firstOrNull;
  String? sortBy;
  bool cartsOnly = false;
  bool busy = false, market = false;
  int tab = 0;
  String query = '';
  String? error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    heartbeat =
        Timer.periodic(const Duration(seconds: 10), (_) => checkAccess());
    run(() async {
      if (widget.client == null)
        api.token = await storage.read(key: sessionKey);
      await load();
    });
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    heartbeat?.cancel();
    api.dispose();
    super.dispose();
  }

  Future<void> run(Future<void> Function() task) async {
    if (busy) return;
    setState(() {
      busy = true;
      error = null;
    });
    try {
      await task();
    } catch (e) {
      if (api.token == null && widget.client == null)
        await storage.delete(key: sessionKey);
      if (mounted) setState(() => error = e.toString());
    } finally {
      if (mounted)
        setState(() {
          busy = false;
          if (hidden || reload) clearDetails();
          if (api.token == null) {
            if (profile != null) {
              counts.clear();
              slots.clear();
              uncertain = null;
            }
            revision = null;
            nearId = null;
            accessPending = false;
            staff = null;
            profile = null;
            history = [];
            businesses = [];
            addresses = [];
          }
        });
      if (mounted && reload && !hidden) {
        reload = false;
        await refresh();
      }
    }
  }

  Future<void> load() async {
    clearDetails();
    shops = (await api.call('catalog') as List).cast<Json>();
    if (api.token != null) {
      revision = (await api.call('auth/access'))['revision'];
      profile = await api.call('profile');
      if (widget.client == null) uncertain = await checkout.pending(journalKey);
      final cart = await api.call('cart') as List;
      for (final shop in shops.where((s) => s['kind'] != 'subsidized')) {
        for (final product in shop['products']) {
          counts.remove(product['id']);
        }
      }
      for (final line in cart) {
        counts[line['product_id']] = line['quantity'];
      }
      addresses = (await api.call('addresses') as List).cast<Json>();
      if (origin == null) nearId = null;
      history = (await api.call('purchases') as List).cast<Json>();
      businesses = (await api.call('seller') as List).cast<Json>();
      staff = await api.call('staff');
      staff!['transfers'] = await api.call('ownership');
      if (!hidden && !reload) accessPending = false;
    }
  }

  Future<void> refresh() => run(load);
  Future<void> login() async {
    final phone = await ask(context, 'شماره موبایل', hint: '۰۹۱۲۱۲۳۴۵۶۷');
    if (phone == null || phone.isEmpty) return;
    await run(() async {
      final result = await api.call('auth/start', {'phone': phone});
      if (!mounted) return;
      final code = await ask(context, 'کد یک‌بارمصرف',
          hint: result['local_code'] == null
              ? 'پیامک را بررسی کنید'
              : 'کد محیط آزمایشی: ${result["local_code"]}');
      if (code == null) return;
      final data =
          await api.call('auth/verify', {'phone': phone, 'code': latin(code)});
      api.token = data['token'];
      if (widget.client == null)
        await storage.write(key: sessionKey, value: api.token);
      final guest = [
        for (final shop in shops.where((s) => s['kind'] != 'subsidized'))
          for (final p in shop['products'])
            if ((counts[p['id']] ?? 0) > 0)
              {'product': p['id'], 'quantity': counts[p['id']]}
      ];
      if (guest.isNotEmpty) {
        final result = await api.call('cart', {'items': guest});
        if (mounted && result['preserved'].isNotEmpty) {
          ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
              content:
                  Text('برای اقلام تکراری یا ناموجود، سبد ذخیره‌شده حفظ شد.')));
        }
      }
      await load();
    });
  }

  Future<void> address([Json? previous]) async {
    final data = await collect(
        context,
        'نشانی من',
        {
          'province': 'استان',
          'city': 'شهر',
          'area': 'محله',
          'details': 'خیابان، پلاک و واحد',
          'latitude': 'عرض جغرافیایی برای ارسال شعاعی',
          'longitude': 'طول جغرافیایی برای ارسال شعاعی',
          'instructions': 'راهنمای تحویل (اختیاری)'
        },
        initial: previous);
    if (data != null)
      await run(() async {
        await api.call(
            'addresses', {...data, if (previous != null) 'id': previous['id']});
        await load();
      });
  }

  Future<void> submit(Json shop, int total, List<Json> items) async {
    if (api.token == null) {
      await login();
      return;
    }
    final int id = shop['id'];
    final reservation = shop['kind'] == 'subsidized';
    Json? chosen;
    if (!reservation &&
        (shop['zones'].isNotEmpty ||
            shop['radius'] == true ||
            shop['pickup_enabled'] == false)) {
      List<Json>? quotes;
      await run(() async {
        quotes = (await api.call('delivery-quotes/$id') as List).cast<Json>();
      });
      if (!mounted || hidden || quotes == null || api.token == null) return;
      chosen = await showDialog<Json>(
          context: context,
          builder: (c) =>
              SimpleDialog(title: const Text('روش دریافت'), children: [
                if (shop['pickup_enabled'] != false)
                  SimpleDialogOption(
                      onPressed: () =>
                          Navigator.pop(c, <String, dynamic>{'fee': 0}),
                      child: Text('حضوری • ${money(total)}')),
                if (quotes!.isEmpty)
                  Padding(
                      padding: const EdgeInsets.all(16),
                      child: Text(shop['radius'] == true
                          ? 'نشانی دارای مختصات در محدوده ارسال پیدا نشد.'
                          : 'نشانی در محدوده ارسال پیدا نشد.')),
                for (final q in quotes!)
                  for (final a in addresses.where((a) => a['id'] == q['id']))
                    SimpleDialogOption(
                        onPressed: () => Navigator.pop(c, q),
                        child: Text(
                            '${a["city"]} • ${a["details"]} • کرایه ${money(q["fee"])} • ${fa(q["minutes"])} دقیقه • مجموع ${money(total + (q["fee"] as int))}')),
                TextButton(
                    onPressed: () =>
                        Navigator.pop(c, <String, dynamic>{'add': true}),
                    child: const Text('افزودن نشانی'))
              ]));
      if (chosen == null || !mounted) return;
      if (chosen['add'] == true) {
        await address();
        return;
      }
      total += chosen['fee'] as int;
    }
    int? credit;
    if (reservation && (profile?['entitlements'] ?? []).isNotEmpty) {
      if (!mounted) return;
      credit = await showDialog<int>(
          context: context,
          builder: (c) =>
              SimpleDialog(title: const Text('سهمیه رزرو'), children: [
                SimpleDialogOption(
                    onPressed: () => Navigator.pop(c, 0),
                    child: const Text('سهمیه عادی')),
                for (final e in profile!['entitlements'])
                  SimpleDialogOption(
                      onPressed: () => Navigator.pop(c, e['id']),
                      child: Text(
                          '${e["quantities"].isEmpty ? "اعتبار اعتراض" : "جبران کسری • باقیمانده انتخاب‌نشده از بین می‌رود"} • تا ${when(e["expires"] + "T00:00:00+03:30").split("·").first}')),
              ]));
      if (credit == null) return;
    }
    final payload = <String, dynamic>{
      if (credit != null && credit > 0) 'entitlement': credit,
      'business': id,
      'total': total,
      if (reservation) 'window': slots[id],
      if (chosen?['id'] != null) 'address': chosen!['id'],
      'items': items
    };
    if (!reservation) {
      if (!mounted) return;
      final needsWork = shop['products'].any((p) =>
          p['made_to_order'] == true &&
          items.any((i) => i['product'] == p['id']));
      final slotsToCheck = <int>[
        if (!needsWork) 0,
        for (final option in shop['production'] ?? [])
          if (!needsWork || option['remaining'] > 0) option['id']
      ];
      if (slotsToCheck.isEmpty) {
        ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(content: Text('زمان تولید قابل انتخاب نیست')));
        return;
      }
      bool confirmed = false;
      await run(() async {
        Json quote;
        if (slotsToCheck.length == 1 && slotsToCheck.first == 0) {
          quote = await api.call('quote', payload);
        } else {
          int offset = 0;
          while (true) {
            final page = slotsToCheck.skip(offset).take(5).toList();
            final results = await api
                .call('quote/options', {...payload, 'slots': page}) as List;
            if (!mounted || hidden || reload || accessPending) return;
            final next = offset + page.length < slotsToCheck.length;
            final selection = await showDialog<int>(
                context: context,
                builder: (c) => SimpleDialog(
                        title: const Text('زمان‌های قابل تحویل'),
                        children: [
                          if (results.isEmpty)
                            const Padding(
                                padding: EdgeInsets.all(16),
                                child: Text(
                                    'بازهٔ مناسب پیدا نشد. موجودی، قیمت و نشانی را بررسی کنید.')),
                          for (int i = 0; i < results.length; i++)
                            SimpleDialogOption(
                                onPressed: () => Navigator.pop(c, i),
                                child: Text(when(results[i]['promised_at']))),
                          if (offset > 0)
                            SimpleDialogOption(
                                onPressed: () => Navigator.pop(c, -1),
                                child: const Text('زمان‌های قبلی')),
                          if (next)
                            SimpleDialogOption(
                                onPressed: () => Navigator.pop(c, -2),
                                child: const Text('زمان‌های بعدی')),
                          SimpleDialogOption(
                              onPressed: () => Navigator.pop(c),
                              child: const Text('بازگشت')),
                        ]));
            if (selection == null ||
                !mounted ||
                hidden ||
                reload ||
                accessPending) return;
            if (selection < 0) {
              offset += selection == -1 ? -5 : 5;
              continue;
            }
            quote = results[selection];
            if (quote['slot'] != 0) payload['production_slot'] = quote['slot'];
            break;
          }
        }
        if (!mounted || hidden || reload || accessPending) return;
        if (payload['production_slot'] != null)
          payload['expected_start'] = quote['free_until'];
        confirmed = await showDialog<bool>(
                context: context,
                builder: (c) => AlertDialog(
                        title: Text(money(total)),
                        content: Text(
                            'پاسخ تا ${when(quote["deadline"])}\nلغو آزاد تا ${when(quote["free_until"])}\nدریافت ${when(quote["promised_at"])}'),
                        actions: [
                          TextButton(
                              onPressed: () => Navigator.pop(c, false),
                              child: const Text('بازگشت')),
                          FilledButton(
                              onPressed: () => Navigator.pop(c, true),
                              child: const Text('ثبت سفارش'))
                        ])) ??
            false;
      });
      if (!confirmed || !mounted) return;
    }
    await sendCheckout(payload);
  }

  Future<void> sendCheckout(Json payload) => run(() async {
        final key = journalKey;
        try {
          final result = await checkout.send(key, payload, api);
          final reservation = result['window'] != null;
          slots.remove(payload['business']);
          for (final item in payload['items']) {
            counts.remove(item['product']);
          }
          tab = reservation ? 1 : 2;
        } finally {
          uncertain = await checkout.pending(key);
        }
        await load();
      });

  Widget shopCard(Json shop) {
    final id = shop['id'] as int;
    final items = <Json>[];
    int total = 0;
    final products = (shop['products'] as List).cast<Json>();
    final windows = (shop['windows'] as List).cast<Json>();
    for (final p in products) {
      final int n = counts[p['id']] ?? 0;
      if (n > 0) {
        items.add({'product': p['id'], 'quantity': n});
        total += n * (p['price'] as int);
      }
    }
    final demand = <int, int>{
      for (final p in products)
        if ((counts[p['id']] ?? 0) > 0)
          p['id']: counts[p['id']]! * (p['units'] as int? ?? 1)
    };
    final canSend = items.isNotEmpty &&
        (!market || total >= (shop['minimum'] ?? 0)) &&
        (market ||
            windows.any((w) => w['id'] == slots[id] && fitsWindow(w, demand)));
    return Card(
        margin: const EdgeInsets.only(bottom: 16),
        child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(shop['name'],
                      style: Theme.of(context).textTheme.titleLarge),
                  Text(
                      '${shop["city"]}  ·  ${shop["area"]}  ·  ${shop["kind"] == "home" ? "خانگی" : market ? "آزاد" : "دولتی"}'),
                  if (origin case final Json address)
                    if (publicDistance(shop, address) case final double km)
                      Text(
                          'فاصلهٔ مستقیم • ${fa(km.toStringAsFixed(2))} کیلومتر')
                    else if (locality(shop, address) < 2)
                      Text(locality(shop, address) == 0
                          ? 'در همین محله'
                          : 'در همین شهر'),
                  if ((shop['public_address'] ?? '').isNotEmpty)
                    Text(shop['public_address']),
                  if ((shop['public_point'] ?? []).isNotEmpty)
                    SelectableText(shop['public_point'].join(', '),
                        textDirection: TextDirection.ltr),
                  for (final date in shop['management_changes'] ?? [])
                    Text('تغییر مدیریت: ${when(date)}'),
                  if (shop['ratings'] != null)
                    ReviewSummary(
                        data: shop['ratings'],
                        more: busy
                            ? null
                            : () => run(() async {
                                  final ratings = shop['ratings'];
                                  final last = ratings['comments'].last;
                                  final cursor = Uri(queryParameters: {
                                    'before': last['id'].toString(),
                                    'updated': last['updated']
                                  });
                                  final page = await api
                                      .call('catalog/$id/comments$cursor');
                                  ratings['comments'].addAll(page['comments']);
                                  ratings['has_more'] = page['has_more'];
                                }),
                        manage: businesses.any((m) =>
                            m['business'] == id && m['role'] != 'operator'),
                        feedback: profile == null || busy
                            ? null
                            : (pk, action, body) => run(() async {
                                  await api.call('feedback/$pk/$action', body);
                                  await load();
                                  if (mounted)
                                    ScaffoldMessenger.of(context).showSnackBar(
                                        const SnackBar(
                                            content: Text('درخواست ثبت شد')));
                                })),
                  const Divider(height: 28),
                  for (final p in products)
                    productRow(p, id, shop['per_order']),
                  if (!market) ...[
                    const SizedBox(height: 10),
                    Text(windows.isEmpty
                        ? 'نوبت خالی نیست'
                        : 'انتخاب زمان مراجعه'),
                    Wrap(spacing: 6, children: [
                      for (final w in windows)
                        ChoiceChip(
                            label: Text(
                                '${when(w["start"])} • ${fa(w["remaining"])} واحد آزاد\n${availability(w, products)}'),
                            selected: slots[id] == w['id'],
                            onSelected: busy || !fitsWindow(w, demand)
                                ? null
                                : (_) => setState(() {
                                      slots[id] = w['id'];
                                    }))
                    ])
                  ],
                  if (market && (shop['minimum'] ?? 0) > 0)
                    Text(
                        'حداقل مبلغ کالا بدون کرایه • ${money(shop["minimum"])}'),
                  if (items.isNotEmpty) ...[
                    const SizedBox(height: 10),
                    if (market && shop['response_minutes'] != null)
                      Text(
                          'مهلت پاسخ در ساعات کاری • ${fa(shop["response_minutes"])} دقیقه'),
                    Text('پرداخت حضوری • ${money(total)}'),
                    const SizedBox(height: 8),
                    FilledButton(
                        onPressed: busy ||
                                !canSend ||
                                uncertain != null ||
                                (api.token != null && profile == null)
                            ? null
                            : () => submit(shop, total, items),
                        child: Text(api.token == null
                            ? 'ورود برای ادامه'
                            : market
                                ? ((shop['zones'] ?? []).isEmpty &&
                                        shop['radius'] != true &&
                                        shop['pickup_enabled'] != false
                                    ? 'ثبت سفارش حضوری'
                                    : 'انتخاب روش دریافت')
                                : 'تأیید نوبت'))
                  ]
                ])));
  }

  Widget productRow(Json p, int shop, int limit) {
    final int id = p['id'], n = counts[id] ?? 0;
    void add(int diff) {
      void update() {
        counts[id] = n + diff;
      }

      if (market && api.token != null) {
        run(() async {
          await api.call('cart', {'product': id, 'quantity': n + diff}, 'PUT');
          update();
        });
      } else {
        setState(update);
      }
    }

    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(p["name"],
          style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 17)),
      if (p['quality'] case final Map quality)
        Text(
            'کیفیت محصول • ${quality["average"] == null ? "امتیاز ناکافی" : fa(quality["average"])} • ${fa(quality["count"])} رأی'),
      if (p["description"] != '') Text(p["description"]),
      if (p["ingredients"] != '') Text(p["ingredients"]),
      if ((p['allergens'] ?? '').isNotEmpty)
        Text('مواد حساسیت‌زا • ${p["allergens"]}'),
      Wrap(crossAxisAlignment: WrapCrossAlignment.center, children: [
        Text(money(p['price'])),
        if (market)
          Text(p['made_to_order'] == true
              ? ' • پیش‌سفارش'
              : ' • ${fa(p["stock"])} عدد'),
        IconButton(
            tooltip: 'افزودن',
            onPressed: busy ||
                    n >= 100 ||
                    n >=
                        (market
                            ? (p['made_to_order'] == true
                                ? 100
                                : p['stock'] as int)
                            : limit)
                ? null
                : () => add(1),
            icon: const Icon(Icons.add_circle_outline)),
        Text(fa(n)),
        IconButton(
            tooltip: 'کاهش',
            onPressed: busy || n < 1 ? null : () => add(-1),
            icon: const Icon(Icons.remove_circle_outline))
      ])
    ]);
  }

  Future<void> change(Json order, String action, [int? work]) async {
    final data = <String, dynamic>{
      if (work != null) 'work': work,
      'version': order['version'],
      'action': action
    };
    if (action == 'start_work') {
      final job = order['work'].firstWhere((j) => j['id'] == work);
      if ((job['alternatives'] ?? []).isNotEmpty) {
        final resource = await showDialog<String>(
            context: context,
            builder: (c) => SimpleDialog(
                    title: const Text('شروع پخت با منبع سازگار'),
                    children: [
                      for (final name in [
                        job['resource'],
                        ...job['alternatives']
                      ])
                        SimpleDialogOption(
                            onPressed: () => Navigator.pop(c, name),
                            child: Text(name))
                    ]));
        if (resource == null) return;
        data['resource'] = resource;
      }
    }
    if (['shortfall', 'report_absence', 'appeal'].contains(action)) {
      if (!mounted) return;
      final reason = await ask(context, labels[action]!,
          numeric: false, hint: 'شرح و علت را ثبت کنید');
      if (reason == null || reason.isEmpty) return;
      data['reason'] = reason;
      if (action == 'shortfall') {
        final counts = <String, int>{};
        for (final line in order['items']) {
          if (!mounted) return;
          final value = await ask(context, 'تعداد تحویلی ${line["name"]}',
              initial: line['quantity'].toString());
          if (value == null) return;
          final n = int.tryParse(latin(value));
          if (n == null || n < 0 || n > line['quantity']) {
            if (mounted)
              ScaffoldMessenger.of(context).showSnackBar(
                  const SnackBar(content: Text('تعداد معتبر نیست')));
            return;
          }
          counts[line['line'].toString()] = n;
        }
        data['delivered'] = counts;
      }
    }
    if (['timing_proposed', 'arrival_update', 'delay_cancel']
        .contains(action)) {
      if (!mounted) return;
      final form = await collect(context, labels[action]!, {
        if (action != 'delay_cancel')
          'delay_minutes':
              'دقیقه تأخیر از زمان تعهد یا اکنون، هرکدام دیرتر است',
        'reason': 'علت تأخیر'
      }, numeric: {
        'delay_minutes'
      });
      if (form == null) return;
      data.addAll(form);
    }
    if (action == 'unconfirmed') {
      if (!mounted) return;
      final reason = await ask(context, 'علت تحویل بدون کد',
          numeric: false, hint: 'این گزارش دسترسی به مقصد را پایان می‌دهد.');
      if (reason == null || reason.isEmpty) return;
      data['reason'] = reason;
    }
    if (['deliver', 'checkin'].contains(action)) {
      if (!mounted) return;
      final code = await handoverCode(context);
      if (code == null) return;
      data['code'] = latin(code);
    }
    if (action == 'move') {
      if (!mounted) return;
      final shop = shops.where((s) => s['id'] == order['business']).firstOrNull;
      final windows = shop?['windows'] as List? ?? [];
      final next = await showDialog<int>(
          context: context,
          builder: (c) =>
              SimpleDialog(title: const Text('زمان جدید'), children: [
                for (final w in windows)
                  if (w['id'] != order['window'] &&
                      fitsWindow(w, {
                        for (final line in order['items'])
                          line['product_id']: (line['quantity'] as int) *
                              (line['units'] as int? ?? 1)
                      }))
                    SimpleDialogOption(
                        onPressed: () => Navigator.pop(c, w['id']),
                        child: Text(when(w['start']))),
                SimpleDialogOption(
                    onPressed: () => Navigator.pop(c),
                    child: const Text('بازگشت'))
              ]));
      if (next == null) return;
      Json? preview;
      await run(() async {
        preview = await api
            .call('purchases/${order["id"]}/move-preview?window=$next');
      });
      if (!mounted || preview == null || hidden) return;
      final approved = await showDialog<bool>(
          context: context,
          builder: (c) => AlertDialog(
                  title: Text('تغییر به ${when(preview!["start"])}'),
                  content: Text(
                      'مهلت لغو آزاد • ${when(preview!["free_until"])}${preview!["late"] == true ? "\nهشدار: لغو پس از این تغییر، دیرهنگام محسوب می‌شود." : ""}'),
                  actions: [
                    TextButton(
                        onPressed: () => Navigator.pop(c),
                        child: const Text('بازگشت')),
                    FilledButton(
                        onPressed: () => Navigator.pop(c, true),
                        child: const Text('تأیید تغییر نوبت'))
                  ]));
      if (approved != true) return;
      data['expected_late'] = preview!['late'];
      data['window'] = next;
    }
    if ([
      'cancel',
      'delay_cancel',
      'accept_time',
      'decline_time',
      'change_pickup',
      'accept_pickup',
      'decline_pickup',
      'reject',
      'complete',
      'confirm_delivery',
      'dispute_delivery',
      'approve_cancel',
      'deny_cancel'
    ].contains(action)) {
      if (!mounted) return;
      final ok = await showDialog<bool>(
          context: context,
          builder: (c) => AlertDialog(
                  title: Text('${labels[action]} تأیید شود؟'),
                  content: action == 'cancel' && order['window'] != null
                      ? const Text(
                          'در لغو دیرهنگام سهمیهٔ نوبت روزانه بازنمی‌گردد.')
                      : action == 'cancel' && order['state'] != 'pending'
                          ? const Text(
                              'پس از مهلت آزاد، لغو نیازمند تأیید فروشنده است. بی‌پاسخی به معنی رد درخواست است و آماده‌سازی ادامه دارد.')
                          : null,
                  actions: [
                    TextButton(
                        onPressed: () => Navigator.pop(c),
                        child: const Text('بازگشت')),
                    FilledButton(
                        onPressed: () => Navigator.pop(c, true),
                        child: const Text('تأیید'))
                  ]));
      if (ok != true) return;
    }
    await run(() async {
      final result = await api.call('purchases/${order["id"]}/actions', data);
      if (mounted && ['expired', 'unresolved'].contains(result['state'])) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(labels[result['state']]!)));
      }
      await load();
    });
  }

  Future<void> amend(Json row, String action, Json data) => run(() async {
        await api.call('purchases/${row["id"]}/actions',
            {'action': action, 'version': row['version'], ...data});
        await load();
      });
  Future<void> reconcile(Json row) async {
    final decisions = <Json>[];
    for (final item in row['items']) {
      if (!mounted) return;
      final int qty = item['quantity'];
      final value = await ask(context, '${item["name"]} • ${fa(qty)} عدد',
          hint: 'تعداد قابل فروش را وارد کنید. باقی‌مانده ضایعات ثبت می‌شود.');
      if (value == null || !mounted) return;
      final n = int.tryParse(latin(value));
      if (n == null || n < 0 || n > qty) {
        ScaffoldMessenger.of(context)
            .showSnackBar(const SnackBar(content: Text('تعداد معتبر نیست')));
        return;
      }
      decisions.add({'line': item['line'], 'returned': n, 'wasted': qty - n});
    }
    await run(() async {
      await api.call('purchases/${row["id"]}/reconcile', {'lines': decisions});
      await load();
    });
  }

  Future<void> courier(Json row, {bool extend = false}) async {
    final data = extend
        ? await collect(
            context, 'تمدید دسترسی همان پیک', {'reason': 'علت تأخیر'})
        : await collect(context, 'لینک خصوصی پیک', {
            'phone': 'شماره موبایل پیک',
            'minutes': 'مدت مسیر از زمان ارسال (دقیقه)'
          }, numeric: {
            'minutes'
          }, initial: {
            'minutes': 30
          });
    if (data == null) return;
    await run(() async {
      final info = await api.call('purchases/${row["id"]}/courier',
          {...data, if (extend) 'extend': true});
      if (mounted && info['pending'] == true) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
            content: Text(
                'درخواست برای پشتیبانی ارسال شد. پس از تأیید دوباره تمدید کنید.')));
        return;
      }
      if (!mounted) return;
      await showDialog<void>(
          context: context,
          builder: (c) => AlertDialog(
                  title: const Text('لینک مخصوص پیک'),
                  content: SingleChildScrollView(
                      child: Column(mainAxisSize: MainAxisSize.min, children: [
                    const Text(
                        'فقط برای پیک ثبت‌شده بفرستید. لینک قبلی دیگر فعال نیست.'),
                    SelectableText(info['url'],
                        textDirection: TextDirection.ltr),
                    Text('اعتبار تا ${when(info["expires"])}')
                  ])),
                  actions: [
                    TextButton(
                        onPressed: () => Navigator.pop(c),
                        child: const Text('بستن'))
                  ]));
    });
  }

  Widget purchase(Json row, {bool seller = false}) {
    final shop = seller
        ? businesses.firstWhere((b) => b['business'] == row['business'])
        : null;
    final state = row['state'];
    final pendingCancel = row['cancel_requested'] == true;
    final proposal = row['amendment'];
    final pendingChange = proposal != null && proposal['outcome'] == '';
    final timing = row['timing'];
    final pendingTime = timing != null && timing['outcome'] == '';
    final actions = pendingChange || pendingTime
        ? <String>[]
        : pendingCancel
            ? (seller
                ? [
                    'approve_cancel',
                    'deny_cancel',
                    if (state == 'accepted') 'prepare',
                    if (state == 'preparing') 'ready'
                  ]
                : <String>[])
            : seller
                ? (state == 'ready' && row['area'] != ''
                    ? ['dispatch']
                    : sellerActions[state] ?? <String>[])
                : state == 'unconfirmed'
                    ? ['confirm_delivery', 'dispute_delivery']
                    : state == 'reserved'
                        ? [if (row['can_move'] == true) 'move', 'cancel']
                        : ['reported', 'referred'].contains(state)
                            ? ['appeal']
                            : ['pending', 'accepted', 'preparing', 'ready']
                                    .contains(state)
                                ? ['cancel']
                                : <String>[];
    return Card(
        child: Padding(
            padding: const EdgeInsets.all(16),
            child:
                Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text('${row["name"]} • شماره ${fa(row["id"])}',
                  style: Theme.of(context).textTheme.titleMedium),
              Text(labels[state] ?? state),
              if (row['promised_at'] != null)
                Text('زمان دریافت: ${when(row["promised_at"])}'),
              if (timing != null)
                Text(
                    '${timing["outcome"] == "eta" ? "زمان تقریبی رسیدن" : "زمان پیشنهادی"} • ${when(timing["proposed"])} • ${timing["reason"]}'),
              if (pendingTime)
                Text(
                    'مهلت پاسخ تا ${when(timing["expires"])} • رد یا بی‌پاسخی موجب لغو بدون جریمه می‌شود'),
              Wrap(children: [
                for (final a in [
                  if (!seller && pendingTime) ...[
                    'accept_time',
                    'decline_time'
                  ],
                  if (seller &&
                      !pendingTime &&
                      !pendingChange &&
                      !pendingCancel) ...[
                    if (state == 'dispatched') 'arrival_update',
                    if (row['can_delay'] == true && row['timing_left'] > 0)
                      'timing_proposed',
                    if (row['timing_left'] != null) 'delay_cancel'
                  ]
                ])
                  TextButton(
                      onPressed: busy ? null : () => change(row, a),
                      child: Text(labels[a]!))
              ]),
              if (seller && ['accepted', 'preparing'].contains(state))
                for (final job in row['work'] ?? [])
                  ListTile(
                      title: Text(
                          '${job["at_risk"] == true ? "خطر تأخیر • " : ""}${job["resource"]} • ${when(job["start"])}'),
                      subtitle: Text(row['items'].firstWhere(
                          (i) => i['product_id'] == job['product'])['name']),
                      trailing: job['finished'] != null
                          ? const Icon(Icons.check)
                          : TextButton(
                              onPressed: busy
                                  ? null
                                  : () => change(
                                      row,
                                      job['started'] == null
                                          ? 'start_work'
                                          : 'end_work',
                                      job['id']),
                              child: Text(
                                  job['started'] == null ? 'شروع' : 'پایان'))),
              if (seller && row['first_name'] != null) Text(row['first_name']),
              if (shop != null &&
                  shop['role'] != 'operator' &&
                  row['area'] != '' &&
                  ['accepted', 'preparing', 'ready', 'dispatched']
                      .contains(state))
                AbsorbPointer(
                    absorbing: busy, child: Assignment(row, shop, changeStaff)),
              if (shop != null &&
                  proposal == null &&
                  !pendingTime &&
                  !pendingCancel &&
                  ['accepted', 'preparing', 'ready'].contains(state) &&
                  row['items'].any((l) => l['stock'] == true))
                TextButton(
                    onPressed: busy
                        ? null
                        : () async {
                            final data =
                                await proposeChange(context, row, shop);
                            if (data != null) await amend(row, 'amend', data);
                          },
                    child: const Text('پیشنهاد اصلاح به علت کسری')),
              if (pendingChange)
                AmendmentCard(
                    key: ValueKey(row['id']),
                    row: row,
                    seller: seller,
                    busy: busy,
                    send: (action, data) => amend(row, action, data)),
              if (pendingCancel)
                const Text('درخواست لغو در انتظار پاسخ فروشنده'),
              if (row['shortfall'] != null)
                Text('علت کسری: ${row["shortfall"]}'),
              if (row['absence_reason'] != null)
                Text('گزارش غیبت: ${row["absence_reason"]}'),
              if (row['quality_issue'] == true)
                const Text(
                    'مهلت تازگی گذشته است. پیش از تحویل با پشتیبانی هماهنگ کنید.'),
              if (row['free_until'] != null &&
                  ['reserved', 'pending', 'accepted', 'preparing', 'ready']
                      .contains(state))
                Text('مهلت لغو آزاد تا ${when(row["free_until"])}'),
              if (seller &&
                  shop?['role'] != 'operator' &&
                  row['reconcile'] == true)
                TextButton(
                    onPressed: busy ? null : () => reconcile(row),
                    child: const Text('بررسی موجودی و ضایعات')),
              if (row["start"] != null) Text(when(row["start"])),
              if (row["end"] != null) Text("پایان بازه: ${when(row['end'])}"),
              for (final line in row['items'])
                Text(
                    '${line["name"]} × ${fa(line["quantity"])} ${line["delivered"] == null ? "" : "• تحویلی ${fa(line['delivered'])}"}'),
              Text(money(row['total'])),
              if (row['area'] != '')
                Text('ارسال به ${row["area"]} • کرایه ${money(row["fee"])}'),
              if ((row['city'] ?? '').isNotEmpty) Text(row['city']),
              if (row['approx_km'] != null)
                Text('فاصله مستقیم تقریبی ${fa(row["approx_km"])} کیلومتر'),
              if (row['destination'] != null) Text(row['destination']),
              if ((row['instructions'] ?? '').isNotEmpty)
                Text(row['instructions']),
              if ((row['point'] ?? []).isNotEmpty)
                SelectableText(row['point'].join(', '),
                    textDirection: TextDirection.ltr),
              if (row['contact'] != null) SelectableText(row['contact']),
              if (seller &&
                  shop?['role'] != 'operator' &&
                  state == 'dispatched' &&
                  row['contact'] != null)
                TextButton(
                    onPressed: busy ? null : () => courier(row),
                    child: const Text('صدور یا جایگزینی لینک پیک')),
              if (seller && state == 'dispatched' && row['contact'] != null)
                TextButton(
                    onPressed: busy ? null : () => courier(row, extend: true),
                    child: const Text('تمدید دسترسی پیک')),
              if (!seller) ...[
                for (final c in row['complaints'] ?? [])
                  Text(
                      'شکایت خصوصی • ${c["text"]} • ${c["decision"] ?? "در انتظار بررسی"}'),
                TextButton(
                    onPressed: busy
                        ? null
                        : () async {
                            final message = await ask(
                                context, 'شکایت خصوصی به پشتیبانی',
                                numeric: false,
                                hint: 'اطلاعات بانکی را وارد نکنید');
                            if (message != null && message.isNotEmpty)
                              await run(() async {
                                await api.call(
                                    'purchases/${row["id"]}/complaints',
                                    {'text': message});
                                await load();
                              });
                          },
                    child: Text(state == 'dispatched'
                        ? 'درخواست فوری پشتیبانی'
                        : 'ثبت شکایت خصوصی'))
              ],
              if (!seller &&
                  [
                    'completed',
                    'bakery_cancelled',
                    'stock_shortfall',
                    'delay_cancelled',
                    'not_delivered'
                  ].contains(state))
                AbsorbPointer(
                    absorbing: busy,
                    child: ReviewForm(
                        order: row,
                        challenge: (id, data) => run(() async {
                              await api.call('moderation/$id', data);
                              await load();
                            }),
                        post: (data) => run(() async {
                              await api.call(
                                  'purchases/${row["id"]}/reviews', data);
                              await load();
                            }),
                        remove: (id) => run(() async {
                              final suffix = id == null ? '' : '?id=$id';
                              await api.call(
                                  'purchases/${row["id"]}/reviews$suffix',
                                  null,
                                  'DELETE');
                              await load();
                            }))),
              if (row['window'] == null &&
                  (row['receipt'] != null ||
                      [
                        'completed',
                        'ready',
                        'dispatched',
                        'unconfirmed',
                        'disputed_delivery'
                      ].contains(state)))
                PaymentPanel(
                    manager: seller && shop?['role'] != 'operator',
                    row: row,
                    seller: seller,
                    busy: busy,
                    send: (action, data) => run(() async {
                          await api.call(
                              'purchases/${row["id"]}/payment/$action', data);
                          await load();
                        })),
              if (seller && row['access_fields'] != null)
                Wrap(children: [
                  TextButton(
                      onPressed: busy
                          ? null
                          : () async {
                              final data = await accessRequest(
                                  context, row['access_fields']);
                              if (data == null || !mounted) return;
                              await run(() async {
                                await api.call(
                                    'purchases/${row["id"]}/access', data);
                                if (mounted)
                                  ScaffoldMessenger.of(context).showSnackBar(
                                      const SnackBar(
                                          content: Text(
                                              'درخواست برای پشتیبانی ثبت شد')));
                              });
                            },
                      child: const Text('درخواست دسترسی موقت')),
                  TextButton(
                      onPressed: busy
                          ? null
                          : () => run(() async {
                                final elapsed = Stopwatch()..start();
                                final grant = await api.call(
                                    'purchases/${row["id"]}/access',
                                    {'action': 'view'});
                                if (mounted && !hidden && !reload)
                                  await showGrant(context, grant, elapsed);
                              }),
                      child: const Text('مشاهده با مجوز پشتیبانی'))
                ]),
              if (row['pickup'] != null)
                Text('محل دریافت فعلی • ${row["pickup"]}'),
              if (row['proposed_pickup'] != null)
                Text('پیشنهاد فروشنده • ${row["proposed_pickup"]}'),
              if (!pendingChange && !pendingTime)
                for (final action in [
                  if (seller && row['can_change_pickup'] == true)
                    'change_pickup',
                  if (!seller && row['proposed_pickup'] != null) ...[
                    'accept_pickup',
                    'decline_pickup'
                  ]
                ])
                  TextButton(
                      onPressed: busy ? null : () => change(row, action),
                      child: Text(labels[action]!)),
              if (row['code'] != null)
                Center(
                    child: Column(children: [
                  QrImageView(
                      data: row['code'],
                      size: 124,
                      backgroundColor: Colors.white),
                  SelectableText(row['code'],
                      style: const TextStyle(fontSize: 24, letterSpacing: 4)),
                  Text(state != 'reserved'
                      ? 'پس از دریافت نان ارائه کنید'
                      : 'کد حضور در نانوایی')
                ])),
              Wrap(spacing: 12, children: [
                for (final a in actions)
                  if (!(a == 'prepare' && (row['work'] ?? []).isNotEmpty))
                    OutlinedButton(
                        onPressed: busy ? null : () => change(row, a),
                        child: Text(a == 'ready' ? 'آماده شد' : labels[a]!))
              ])
            ])));
  }

  Widget older(List rows, {Json? business}) {
    final closed = rows.where((row) => row['closed'] == true);
    if (closed.isEmpty || closed.length % 100 != 0) {
      return const SizedBox.shrink();
    }
    return TextButton(
        onPressed: busy
            ? null
            : () => run(() async {
                  final cursor = closed.last['id'];
                  final path = business == null ? 'purchases' : 'seller';
                  final page = await api.call('$path?before=$cursor') as List;
                  final List more = business == null
                      ? page
                      : page.firstWhere((b) =>
                          b['business'] == business['business'])['purchases'];
                  if (more.isEmpty && mounted) {
                    ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
                        content: Text('به پایان تاریخچه رسیدید.')));
                  }
                  rows.addAll(more.cast<Json>());
                }),
        child: const Text('نمایش سوابق قدیمی‌تر'));
  }

  List<Widget> body() {
    if (hidden) return [];
    if (tab == 0) {
      final results = shops
          .where((s) =>
              (s['kind'] != 'subsidized') == market &&
              (!market ||
                  !cartsOnly ||
                  s['products'].any((p) => (counts[p['id']] ?? 0) > 0)) &&
              [
                s['name'],
                s['city'],
                s['area'],
                for (final p in s['products']) p['name']
              ].join(' ').contains(market && cartsOnly ? '' : query.trim()))
          .toList();
      final selected = origin;
      if (selected != null) {
        results.sort((a, b) => compareNearby(a, b, selected));
      } else if (sortBy != null) {
        num score(Json shop) => shop['ratings']?[sortBy]?['average'] ?? -1;
        results.sort((a, b) {
          final diff = score(b).compareTo(score(a));
          return diff != 0 ? diff : a['id'].compareTo(b['id']);
        });
      }
      return [
        Row(children: [
          for (final v in [false, true]) ...[
            if (v) const SizedBox(width: 10),
            ServiceBanner(
                market: v,
                active: market == v,
                onTap: () => setState(() => market = v))
          ]
        ]),
        Row(children: [
          PopupMenuButton<String>(
              tooltip: 'مرتب‌سازی',
              initialValue:
                  selected == null ? sortBy ?? 'name' : 'near-$nearId',
              onSelected: (v) => setState(() {
                    nearId = v.startsWith('near-')
                        ? int.parse(v.substring(5))
                        : null;
                    sortBy = nearId != null || v == 'name' ? null : v;
                  }),
              itemBuilder: (c) => [
                    for (final entry in {
                      'name': 'نام',
                      for (final a in addresses)
                        'near-${a["id"]}':
                            'نزدیک به ${a["city"]} • ${a["area"]} • ${a["details"]}',
                      'quality': 'کیفیت نان',
                      'service': 'خدمات فروشنده'
                    }.entries)
                      PopupMenuItem(value: entry.key, child: Text(entry.value))
                  ],
              icon: Icon(Icons.sort,
                  color: sortBy == null && selected == null
                      ? null
                      : Theme.of(context).colorScheme.primary)),
          if (market)
            Flexible(
                child: FilterChip(
                    label: const Text('سبدهای خرید من'),
                    selected: cartsOnly,
                    onSelected: (v) => setState(() => cartsOnly = v)))
        ]),
        if (selected != null)
          Text(
              'نزدیک به ${selected["area"]} • ابتدا فاصلهٔ مستقیم تا موقعیت‌های عمومی، سپس محله و شهر مشترک'),
        if (!market || !cartsOnly)
          TextFormField(
              initialValue: query,
              onChanged: (v) => setState(() => query = v),
              decoration: const InputDecoration(
                  prefixIcon: Icon(Icons.search),
                  hintText: 'جست‌وجوی نان، نانوایی یا محله')),
        const SizedBox(height: 16),
        if (!busy && results.isEmpty && error == null)
          const Text('نتیجه‌ای پیدا نشد.'),
        ...results.map(shopCard)
      ];
    }
    if (profile == null)
      return [
        FilledButton(
            onPressed: busy ? null : login,
            child: const Text('ورود با شماره موبایل'))
      ];
    if (tab < 3) {
      final rows = history.where((x) => (x['window'] != null) == (tab == 1));
      return [
        if (rows.isEmpty)
          Text(tab == 1 ? 'هنوز نوبتی ندارید.' : 'هنوز سفارشی ندارید.'),
        for (final x in rows) purchase(x),
        older(history)
      ];
    }
    return [
      ListTile(
          title: Text(profile!['name'] == '' ? 'حساب من' : profile!['name']),
          subtitle: Text(fa(profile!['phone'])),
          trailing: IconButton(
              tooltip: 'ویرایش نام',
              icon: const Icon(Icons.edit_outlined),
              onPressed: busy
                  ? null
                  : () async {
                      final name = await ask(context, 'نام شما',
                          numeric: false, initial: profile!['name']);
                      if (name != null)
                        await run(() async {
                          profile = await api.call(
                              'profile', {'name': name}, 'PATCH');
                        });
                    })),
      if (profile!['attendance'] case final Map stats)
        ListTile(
            title: Text(
                'لغو دیرهنگام در ${fa(stats["days"])} روز • ${fa(stats["late"])}'),
            subtitle: Text(
                'معادل ${fa(stats["equivalent"])} عدم حضور • مجموع عدم حضور قطعی ${fa(stats["confirmed_all_time"])}')),
      ExpansionTile(title: const Text('نشانی‌ها'), children: [
        for (final a in addresses)
          ListTile(
              title: Text('${a["city"]} • ${a["area"]}'),
              subtitle: Text(a['details']),
              onTap: busy ? null : () => address(a),
              trailing: IconButton(
                  icon: const Icon(Icons.delete_outline),
                  tooltip: 'حذف نشانی',
                  onPressed: busy
                      ? null
                      : () async {
                          final yes = await showDialog<bool>(
                              context: context,
                              builder: (c) => AlertDialog(
                                      title: const Text('نشانی حذف شود؟'),
                                      actions: [
                                        TextButton(
                                            onPressed: () => Navigator.pop(c),
                                            child: const Text('انصراف')),
                                        FilledButton(
                                            onPressed: () =>
                                                Navigator.pop(c, true),
                                            child: const Text('حذف'))
                                      ]));
                          if (yes == true)
                            await run(() async {
                              await api.call(
                                  'addresses?id=${a["id"]}', null, 'DELETE');
                              await load();
                            });
                        })),
        TextButton(
            onPressed: busy ? null : () => address(),
            child: const Text('افزودن نشانی'))
      ]),
      for (final t in staff?['transfers'] ?? [])
        AbsorbPointer(absorbing: busy, child: TransferCard(t, transfer)),
      if (staff != null)
        AbsorbPointer(absorbing: busy, child: StaffInbox(staff!, changeStaff)),
      if (profile!['can_apply'] == true)
        TextButton(
            onPressed: busy
                ? null
                : () async {
                    final data = await application(context);
                    if (data != null)
                      await run(() async {
                        await api.call('seller/apply', data);
                        await load();
                      });
                  },
            child: const Text('درخواست فروشندگی'))
      else if (!businesses.any((m) => m['role'] == 'owner'))
        const Text('درخواست فروشندگی در انتظار بررسی یا غیرفعال است.'),
      for (final business in businesses) ...[
        const Divider(),
        Text('پنل فروش • ${business["name"]}',
            style: Theme.of(context).textTheme.titleLarge),
        AbsorbPointer(absorbing: busy, child: Team(business, changeStaff)),
        if (business['role'] != 'operator')
          TextButton(
              onPressed: busy
                  ? null
                  : () => run(() async {
                        final report = await api
                            .call('seller/${business["business"]}/report');
                        if (mounted && !hidden && !reload)
                          await showSellerReport(context, report);
                      }),
              child: const Text('گزارش عملکرد و وصول وجه')),
        if (business['role'] == 'owner')
          TextButton(
              onPressed: busy
                  ? null
                  : () => transfer('start', business['business'], {}),
              child: const Text('انتقال مالکیت')),
        if (business['role'] != 'operator')
          AbsorbPointer(
              absorbing: busy,
              child: ShopControls(
                  shop: business,
                  submit: (action, data) => run(() async {
                        await api.call(
                            'seller/${business["business"]}/$action', data);
                        await load();
                      }))),
        if (business['purchases'].isEmpty) const Text('درخواستی ثبت نشده است.'),
        for (final row in business['purchases']) purchase(row, seller: true),
        older(business['purchases'], business: business)
      ],
      for (final all in [false, true])
        OutlinedButton(
            onPressed: busy
                ? null
                : () => run(() async {
                      if (all) {
                        await api.call('auth/logout-all', {});
                      }
                      try {
                        if (!all) await api.call('auth/logout', {});
                      } finally {
                        api.token = null;
                        if (widget.client == null)
                          await storage.delete(key: sessionKey);
                        counts.clear();
                        slots.clear();
                        uncertain = null;
                      }
                    }),
            child: Text(all ? 'خروج از همه دستگاه‌ها' : 'خروج'))
    ];
  }

  @override
  Widget build(BuildContext context) => Scaffold(
      appBar: AppBar(
          title: const Row(children: [
            Icon(Icons.bakery_dining, size: 34),
            SizedBox(width: 8),
            Text('نان‌یار', style: TextStyle(fontWeight: FontWeight.bold))
          ]),
          actions: [
            if (!accessPending && profile != null)
              IconButton(
                  tooltip: 'اعلان‌ها',
                  icon: const Icon(Icons.notifications_none),
                  onPressed: busy
                      ? null
                      : () => run(() async {
                            final notes =
                                await api.call("notifications") as List;
                            if (!context.mounted ||
                                hidden ||
                                reload ||
                                accessPending) return;
                            final seen = await showDialog<int>(
                                context: context,
                                builder: (c) => SimpleDialog(
                                        title: const Text('اعلان‌ها'),
                                        children: [
                                          if (notes.isEmpty)
                                            const ListTile(
                                                title: Text('اعلانی ندارید.')),
                                          for (final n in notes)
                                            ListTile(
                                                onTap: () =>
                                                    Navigator.pop(c, n['id']),
                                                trailing: n['viewed_at'] == null
                                                    ? const Icon(Icons
                                                        .mark_email_unread_outlined)
                                                    : null,
                                                title: Text(n['number'] == null
                                                    ? n['shop']
                                                    : '${n["shop"]} • ${fa(n["number"])}'),
                                                subtitle: Text(
                                                    '${labels[n["action"]] ?? "به‌روزرسانی"} • ${when(n["created"])}'))
                                        ]));
                            if (seen != null)
                              await api.call('notifications', {'id': seen});
                          })),
            IconButton(
                tooltip: 'به‌روزرسانی',
                onPressed: busy ? null : refresh,
                icon: const Icon(Icons.refresh))
          ]),
      body: SafeArea(
          child: Center(
              child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 640),
                  child: RefreshIndicator(
                      onRefresh: refresh,
                      child: ListView(
                          key: ValueKey(tab),
                          physics: const AlwaysScrollableScrollPhysics(),
                          padding: const EdgeInsets.all(16),
                          children: [
                            if (busy) const LinearProgressIndicator(),
                            if (error != null)
                              ListTile(
                                  title: Text(error!),
                                  trailing: TextButton(
                                      onPressed: refresh,
                                      child: const Text("تلاش دوباره"))),
                            if (!accessPending &&
                                uncertain != null &&
                                profile != null)
                              ListTile(
                                  title: Text(
                                      'وضعیت ثبت ${money(uncertain!["total"])} مشخص نیست'),
                                  subtitle: const Text(
                                      'با همان شناسه، نتیجه را دریافت یا درخواست قبلی را ثبت کنید.'),
                                  trailing: TextButton(
                                      onPressed: busy
                                          ? null
                                          : () => sendCheckout(uncertain!),
                                      child: const Text('ادامه'))),
                            if (accessPending)
                              const Text(
                                  'برای نمایش اطلاعات حساب، اتصال را بررسی کنید.')
                            else
                              ...body()
                          ]))))),
      bottomNavigationBar: NavigationBar(
          selectedIndex: tab,
          onDestinationSelected: (i) => setState(() => tab = i),
          destinations: const [
            NavigationDestination(
                icon: Icon(Icons.home_outlined), label: 'خانه'),
            NavigationDestination(
                icon: Icon(Icons.event_outlined), label: 'نوبت‌ها'),
            NavigationDestination(
                icon: Icon(Icons.shopping_bag_outlined), label: 'سفارش‌ها'),
            NavigationDestination(
                icon: Icon(Icons.person_outline), label: 'حساب کاربری')
          ]));
}
