import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:qr_flutter/qr_flutter.dart';
import 'package:uuid/uuid.dart';
import 'api.dart';
import 'ui.dart';

void main() => runApp(const NanYar());

class NanYar extends StatelessWidget {
  const NanYar({super.key});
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
      home: const Home());
}

class Home extends StatefulWidget {
  const Home({super.key});
  @override
  State<Home> createState() => _HomeState();
}

class _HomeState extends State<Home> {
  final api = Api();
  final counts = <int, int>{}, slots = <int, int>{};
  final keys = <int, String>{};
  List<Json> shops = [], history = [], businesses = [];
  Json? profile;
  bool busy = false, market = false;
  int tab = 0;
  String query = '';
  String? error;

  @override
  void initState() {
    super.initState();
    refresh();
  }

  @override
  void dispose() {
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
      if (mounted) setState(() => error = e.toString());
    } finally {
      if (mounted)
        setState(() {
          busy = false;
          if (api.token == null) {
            profile = null;
            history = [];
            businesses = [];
          }
        });
    }
  }

  Future<void> load() async {
    shops = (await api.call('catalog') as List).cast<Json>();
    if (api.token != null) {
      profile = await api.call('profile');
      history = (await api.call('purchases') as List).cast<Json>();
      businesses = (await api.call('seller') as List).cast<Json>();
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
          await api.call('auth/verify', {'phone': phone, 'code': code});
      api.token = data['token'];
      await load();
    });
  }

  Future<void> submit(Json shop, int total, List<Json> items) async {
    if (api.token == null) {
      await login();
      return;
    }
    int id = shop['id'];
    final reservation = shop['kind'] == 'subsidized';
    final payload = <String, dynamic>{
      'request_id': keys.putIfAbsent(id, () => const Uuid().v4()),
      'business': id,
      'total': total,
      if (reservation) 'window': slots[id],
      'items': items
    };
    await run(() async {
      await api.call('purchases', payload);
      keys.remove(id);
      slots.remove(id);
      for (final row in items) {
        counts.remove(row['product']);
      }
      tab = reservation ? 1 : 2;
      await load();
    });
  }

  Widget shopCard(Json shop) {
    final id = shop['id'] as int;
    final items = <Json>[];
    int total = 0;
    final products = (shop['products'] as List).cast<Json>();
    final windows = (shop['windows'] as List).cast<Json>();
    for (final p in products) {
      int n = counts[p['id']] ?? 0;
      if (n > 0) {
        items.add({'product': p['id'], 'quantity': n});
        total += n * (p['price'] as int);
      }
    }
    final canSend = items.isNotEmpty &&
        (market || windows.any((w) => w['id'] == slots[id]));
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
                  const Divider(height: 28),
                  for (final p in products) productRow(p, id),
                  if (!market) ...[
                    const SizedBox(height: 10),
                    Text(windows.isEmpty
                        ? 'نوبت خالی نیست'
                        : 'انتخاب زمان مراجعه'),
                    Wrap(spacing: 6, children: [
                      for (final w in windows)
                        ChoiceChip(
                            label: Text(
                                '${when(w["start"])} • ${fa(w["remaining"])} واحد آزاد'),
                            selected: slots[id] == w['id'],
                            onSelected: busy
                                ? null
                                : (_) => setState(() {
                                      slots[id] = w['id'];
                                      keys.remove(id);
                                    }))
                    ])
                  ],
                  if (items.isNotEmpty) ...[
                    const SizedBox(height: 10),
                    Text('پرداخت حضوری • ${money(total)}'),
                    const SizedBox(height: 8),
                    FilledButton(
                        onPressed: busy || !canSend
                            ? null
                            : () => submit(shop, total, items),
                        child: Text(api.token == null
                            ? 'ورود برای ادامه'
                            : market
                                ? 'ثبت سفارش حضوری'
                                : 'تأیید نوبت'))
                  ]
                ])));
  }

  Widget productRow(Json p, int shop) {
    int id = p['id'], n = counts[id] ?? 0;
    void add(int diff) => setState(() {
          counts[id] = n + diff;
          keys.remove(shop);
        });
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(p["name"],
          style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 17)),
      if (p["description"] != '') Text(p["description"]),
      if (p["ingredients"] != '') Text(p["ingredients"]),
      Wrap(crossAxisAlignment: WrapCrossAlignment.center, children: [
        Text(money(p['price'])),
        if (market) Text(' • ${fa(p["stock"])} عدد'),
        IconButton(
            tooltip: 'افزودن',
            onPressed: busy || n >= (market ? p['stock'] as int : 5)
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

  Future<void> change(Json order, String action) async {
    final data = <String, dynamic>{
      'version': order['version'],
      'action': action
    };
    if (['deliver', 'checkin'].contains(action)) {
      final code = await ask(context, 'کد شش رقمی مشتری');
      if (code == null) return;
      data['code'] = code;
    }
    if (action == 'move') {
      final shop = shops.where((s) => s['id'] == order['business']).firstOrNull;
      final windows = shop?['windows'] as List? ?? [];
      final next = await showDialog<int>(
          context: context,
          builder: (c) =>
              SimpleDialog(title: const Text('زمان جدید'), children: [
                for (final w in windows)
                  if (w['id'] != order['window'])
                    SimpleDialogOption(
                        onPressed: () => Navigator.pop(c, w['id']),
                        child: Text(when(w['start']))),
                SimpleDialogOption(
                    onPressed: () => Navigator.pop(c),
                    child: const Text('بازگشت'))
              ]));
      if (next == null) return;
      data['window'] = next;
    }
    if (['cancel', 'reject', 'complete'].contains(action)) {
      if (!mounted) return;
      final ok = await showDialog<bool>(
          context: context,
          builder: (c) => AlertDialog(
                  title: Text('${labels[action]} تأیید شود؟'),
                  content: action == 'cancel' && order['window'] != null
                      ? const Text(
                          'در لغو دیرهنگام سهمیهٔ نوبت روزانه بازنمی‌گردد.')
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
      await api.call('purchases/${order["id"]}/actions', data);
      await load();
    });
  }

  Widget purchase(Json row, {bool seller = false}) {
    final state = row['state'];
    final actions = seller
        ? sellerActions[state] ?? <String>[]
        : state == 'reserved'
            ? ['move', 'cancel']
            : state == 'pending'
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
              if (row["start"] != null) Text(when(row["start"])),
              for (final line in row['items'])
                Text('${line["name"]} × ${fa(line["quantity"])}'),
              Text(money(row['total'])),
              if (row['pickup'] != null) Text(row['pickup']),
              if (row['code'] != null)
                Center(
                    child: Column(children: [
                  QrImageView(
                      data: row['code'],
                      size: 124,
                      backgroundColor: Colors.white),
                  SelectableText(row['code'],
                      style: const TextStyle(fontSize: 24, letterSpacing: 4)),
                  Text(state == 'ready'
                      ? 'پس از دریافت نان ارائه کنید'
                      : 'کد حضور در نانوایی')
                ])),
              Wrap(spacing: 12, children: [
                for (final a in actions)
                  OutlinedButton(
                      onPressed: busy ? null : () => change(row, a),
                      child: Text(a == 'ready' ? 'آماده شد' : labels[a]!))
              ])
            ])));
  }

  List<Widget> body() {
    if (tab == 0) {
      final results = shops.where((s) =>
          (s['kind'] != 'subsidized') == market &&
          [
            s['name'],
            s['city'],
            s['area'],
            for (final p in s['products']) p['name']
          ].join(' ').contains(query.trim()));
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
        const SizedBox(height: 18),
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
        for (final x in rows) purchase(x)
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
      for (final business in businesses) ...[
        const Divider(),
        Text('پنل فروش • ${business["name"]}',
            style: Theme.of(context).textTheme.titleLarge),
        if (business['purchases'].isEmpty) const Text('درخواستی ثبت نشده است.'),
        for (final row in business['purchases']) purchase(row, seller: true)
      ],
      OutlinedButton(
          onPressed: busy
              ? null
              : () => run(() async {
                    await api.call('auth/logout', {});
                    api.token = null;
                    counts.clear();
                    slots.clear();
                    keys.clear();
                  }),
          child: const Text('خروج'))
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
