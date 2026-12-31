import 'package:material_ui/material_ui.dart';
import 'api.dart';
import 'package:uuid/uuid.dart';
import 'ui.dart';

Future<Json?> collect(
    BuildContext context, String title, Map<String, String> labels,
    {Set<String> numeric = const {}, Json? initial}) {
  final form = GlobalKey<FormState>();
  final result = <String, dynamic>{};
  return showDialog<Json>(
      context: context,
      builder: (ctx) => AlertDialog(
              title: Text(title),
              content: SingleChildScrollView(
                  child: Form(
                      key: form,
                      child: Column(mainAxisSize: MainAxisSize.min, children: [
                        for (final entry in labels.entries)
                          Padding(
                              padding: const EdgeInsets.only(bottom: 10),
                              child: TextFormField(
                                  initialValue:
                                      initial?[entry.key]?.toString() ?? '',
                                  decoration:
                                      InputDecoration(labelText: entry.value),
                                  keyboardType: numeric.contains(entry.key)
                                      ? TextInputType.number
                                      : TextInputType.text,
                                  validator: (value) {
                                    final v = value!.trim();
                                    if (v.isEmpty &&
                                        !{
                                          'description',
                                          'allergens',
                                          'province',
                                          'latitude',
                                          'longitude',
                                          'alternatives',
                                          'instructions',
                                          'separate_pickup'
                                        }.contains(entry.key))
                                      return 'این قسمت را تکمیل کنید';
                                    if ({'latitude', 'longitude', 'km'}
                                        .contains(entry.key)) {
                                      final value = double.tryParse(
                                          latin(v).replaceAll('٫', '.'));
                                      if (v.isNotEmpty &&
                                          (value == null ||
                                              !value.isFinite ||
                                              (entry.key == 'km' &&
                                                  value <= 0)))
                                        return 'عدد معتبر وارد کنید';
                                      result[entry.key] = value;
                                    } else if (numeric.contains(entry.key)) {
                                      final n = int.tryParse(latin(v));
                                      if (n == null ||
                                          n <
                                              ({
                                                'fee',
                                                'extra_minutes',
                                                'buffer_minutes',
                                                'transport_minutes',
                                                'available',
                                                'age',
                                                'minimum',
                                                'prepare_minutes'
                                              }.contains(entry.key)
                                                  ? 0
                                                  : 1))
                                        return 'عدد مثبت وارد کنید';
                                      result[entry.key] = n;
                                    } else {
                                      result[entry.key] = v;
                                    }
                                    return null;
                                  }))
                      ]))),
              actions: [
                TextButton(
                    onPressed: () => Navigator.pop(ctx),
                    child: const Text('بازگشت')),
                FilledButton(
                    onPressed: () {
                      if (form.currentState!.validate())
                        Navigator.pop(ctx, result);
                    },
                    child: const Text('ثبت'))
              ]));
}

Future<Json?> application(BuildContext context) async {
  final type = await showDialog<String>(
      context: context,
      builder: (c) =>
          SimpleDialog(title: const Text('نوع کسب‌وکار'), children: [
            for (final e in {
              'home': 'فروشنده خانگی',
              'bakery': 'نانوایی آزاد',
              'subsidized': 'نانوایی دولتی'
            }.entries)
              SimpleDialogOption(
                  onPressed: () => Navigator.pop(c, e.key),
                  child: Text(e.value))
          ]));
  if (type == null || !context.mounted) return null;
  final data = await collect(context, 'درخواست فروشندگی', {
    'name': 'نام کسب‌وکار',
    'city': 'شهر',
    'area': 'محله',
    'pickup': 'نشانی دریافت حضوری'
  });
  if (data == null) return null;
  return {...data, 'kind': type};
}

class ShopControls extends StatelessWidget {
  const ShopControls({super.key, required this.shop, required this.submit});
  final Json shop;
  final Future<void> Function(String, Json) submit;
  @override
  Widget build(BuildContext context) {
    final subsidized = shop['kind'] == 'subsidized';
    Json? category(int? id) {
      for (final k in shop['bread_types']) {
        if (k['id'] == id) return k;
      }
      return null;
    }

    Future<void> product([Json? p]) async {
      final data = await collect(
          context,
          'مشخصات نان',
          {
            'name': 'نام نان',
            'price': 'قیمت به تومان',
            'ingredients': 'ترکیبات',
            'allergens': 'مواد حساسیت‌زا (اختیاری)',
            'description': 'توضیحات',
            if (subsidized) 'units': 'واحد ظرفیت هر نان'
          },
          numeric: {'price', 'units'},
          initial: p);
      if (data != null &&
          p?['bread_type_id'] == null &&
          shop['bread_types'].isNotEmpty) {
        if (!context.mounted) return;
        final kind = await showDialog<int>(
            context: context,
            builder: (c) => SimpleDialog(
                    title: Text(subsidized
                        ? 'نوع نان برای سهمیه و جبران'
                        : 'نوع نان و زمان تازگی'),
                    children: [
                      for (final k in shop['bread_types'])
                        SimpleDialogOption(
                            onPressed: () => Navigator.pop(c, k['id']),
                            child: Text(k['name']))
                    ]));
        if (kind == null) return;
        data['bread_type'] = kind;
      }
      final k = category(data?['bread_type'] ?? p?['bread_type_id']);
      if (data != null && !subsidized && k?['fresh_default'] != null) {
        if (!context.mounted) return;
        final limit = await collect(context, 'تازگی محصول', {
          'fresh_minutes': 'دقیقه بین ${k!["fresh_min"]} و ${k["fresh_max"]}'
        }, numeric: {
          'fresh_minutes'
        }, initial: {
          'fresh_minutes': p?['fresh_minutes'] ?? k['fresh_default']
        });
        if (limit == null) return;
        data.addAll(limit);
      }
      if (data != null)
        await submit('products', {...data, if (p != null) 'id': p['id']});
    }

    Future<void> production() async {
      const fields = {
        'delay': 'شروع چند دقیقه دیگر',
        'duration': 'طول شیفت به دقیقه',
        'capacity': 'ظرفیت پیش‌سفارش'
      };
      final form = await collect(context, 'شیفت تولید و زمان دریافت', fields,
          numeric: fields.keys.toSet());
      if (form == null) return;
      final start =
          DateTime.now().toUtc().add(Duration(minutes: form.remove('delay')));
      final end = start.add(Duration(minutes: form.remove('duration')));
      await submit('production', {
        ...form,
        'start': start.toIso8601String(),
        'end': end.toIso8601String()
      });
    }

    Future<void> recipe(Json p) async {
      const fields = {
        'resource': 'منبع تولید',
        'alternatives': 'منابع سازگار اختیاری با ویرگول',
        'first_minutes': 'زمان اولین پخت به دقیقه',
        'batch_size': 'تعداد در هر پخت',
        'extra_minutes': 'زمان هر پخت بعدی (ثابت: صفر)',
        'fresh_minutes': 'تازگی پس از پخت به دقیقه'
      };
      final form = await collect(context, 'تنظیم پخت سفارشی', fields, numeric: {
        'first_minutes',
        'batch_size',
        'extra_minutes',
        'fresh_minutes'
      }, initial: {
        ...p,
        'alternatives': (p['alternatives'] ?? []).join('، ')
      });
      if (form != null) {
        form['alternatives'] = (form['alternatives'] as String)
            .split(RegExp('[،,]'))
            .map((v) => v.trim())
            .where((v) => v.isNotEmpty)
            .toList();
        await submit(
            'products', {'id': p['id'], 'made_to_order': true, ...form});
      }
    }

    Future<void> batch(Json p) async {
      final shared = shop['shared_stock'] == true;
      final data = await collect(context, 'پخت تازه • ${p["name"]}', {
        'produced': 'تعداد کل پخت',
        if (!shared) 'available': 'تعداد سهم آنلاین',
        'age': 'چند دقیقه از پایان پخت گذشته؟',
        if (category(p['bread_type_id'])?['fresh_default'] == null)
          'minutes': 'مهلت تازگی از زمان پخت (دقیقه)'
      }, numeric: {
        'available',
        'produced',
        'age',
        'minutes'
      }, initial: {
        'age': 0
      });
      if (data == null) return;
      final int age = data.remove('age');
      if (age > 0 && age <= 1440)
        data['baked'] = DateTime.now()
            .toUtc()
            .subtract(Duration(minutes: age))
            .toIso8601String();
      if (age > 1440) {
        if (context.mounted)
          ScaffoldMessenger.of(context).showSnackBar(
              const SnackBar(content: Text('مهلت این پخت گذشته است')));
        return;
      }
      if (shared) data['available'] = data['produced'];
      await submit('batches', {...data, 'product': p['id']});
    }

    Future<void> inventory(Json batch, String operation, String label) async {
      final data = await collect(context, label, {'quantity': 'تعداد'},
          numeric: {'quantity'});
      if (data != null)
        await submit('inventory', {
          'batch': batch['id'],
          'operation': operation,
          ...data,
          'request_id': const Uuid().v4()
        });
    }

    Future<bool> choosePools(Json data, int total) async {
      final products = (shop['products'] as List)
          .cast<Json>()
          .where((p) => p['active'] == true)
          .toList();
      if (products.length < 2) return true;
      final pools = <Json>[];
      final selected = <int>{};
      int left = total;
      final ok = await showDialog<bool>(
          context: context,
          builder: (c) => StatefulBuilder(builder: (c, update) {
                final assigned =
                    pools.expand((p) => p['products'] as List).toSet();
                return AlertDialog(
                    title: const Text('خطوط تولید'),
                    content: SingleChildScrollView(
                        child:
                            Column(mainAxisSize: MainAxisSize.min, children: [
                      Text(pools.isEmpty
                          ? 'پیش‌فرض یک ظرفیت مشترک است. برای تفکیک، نان‌های هر خط را انتخاب کنید.'
                          : 'فقط نان‌های تخصیص‌یافته قابل رزرو خواهند بود.'),
                      for (final pool in pools)
                        ListTile(
                            title: Text(
                                '${pool["name"]} • ${fa(pool["total"])} واحد'),
                            subtitle: Text(products
                                .where(
                                    (p) => pool['products'].contains(p['id']))
                                .map((p) => p['name'])
                                .join('، ')),
                            trailing: IconButton(
                                icon: const Icon(Icons.delete_outline),
                                onPressed: () => update(() {
                                      left += pool['total'] as int;
                                      pools.remove(pool);
                                    }))),
                      Text('ظرفیت تخصیص‌نیافته • ${fa(left)}'),
                      for (final p
                          in products.where((p) => !assigned.contains(p['id'])))
                        CheckboxListTile(
                            value: selected.contains(p['id']),
                            title: Text(p['name']),
                            onChanged: (v) => update(() {
                                  if (v == true) {
                                    selected.add(p['id']);
                                  } else {
                                    selected.remove(p['id']);
                                  }
                                })),
                      TextButton(
                          onPressed: selected.isEmpty || left == 0
                              ? null
                              : () async {
                                  final values = await collect(c, 'خط تولید',
                                      {'name': 'نام خط', 'total': 'ظرفیت خط'},
                                      numeric: {'total'},
                                      initial: {'total': left});
                                  if (values == null || !c.mounted) return;
                                  if (values['total'] > left ||
                                      pools.any(
                                          (p) => p['name'] == values['name'])) {
                                    await showDialog<void>(
                                        context: c,
                                        builder: (d) => AlertDialog(
                                                title: const Text(
                                                    'ظرفیت بیش از حد یا نام تکراری است'),
                                                actions: [
                                                  TextButton(
                                                      onPressed: () =>
                                                          Navigator.pop(d),
                                                      child:
                                                          const Text('بازگشت'))
                                                ]));
                                    return;
                                  }
                                  update(() {
                                    pools.add({
                                      ...values,
                                      'products': selected.toList()
                                    });
                                    left -= values['total'] as int;
                                    selected.clear();
                                  });
                                },
                          child: const Text('ثبت خط'))
                    ])),
                    actions: [
                      TextButton(
                          onPressed: () => Navigator.pop(c),
                          child: const Text('انصراف')),
                      FilledButton(
                          onPressed: selected.isNotEmpty ||
                                  (pools.isNotEmpty && left != 0)
                              ? null
                              : () => Navigator.pop(c, true),
                          child: Text(
                              pools.isEmpty ? 'ظرفیت مشترک' : 'تأیید خطوط'))
                    ]);
              }));
      if (ok != true) return false;
      data['pools'] = pools;
      return true;
    }

    Future<void> window() async {
      final data = await collect(context, 'بازه جدید', {
        'delay': 'چند دقیقه دیگر شروع شود؟',
        'minutes': 'مدت (۱۵، ۳۰، ۴۵ یا ۶۰)',
        'capacity': 'ظرفیت آنلاین'
      }, numeric: {
        'delay',
        'minutes',
        'capacity'
      }, initial: {
        'minutes': 30
      });
      if (data == null) return;
      final t =
          DateTime.now().toUtc().add(Duration(minutes: data.remove('delay')));
      data['start'] = DateTime.utc(t.year, t.month, t.day, t.hour, t.minute + 1)
          .toIso8601String();
      if (!context.mounted || !await choosePools(data, data['capacity']))
        return;
      await submit('windows', data);
    }

    Future<void> shift() async {
      const fields = {
        'delay': 'چند دقیقه دیگر شروع شود؟',
        'duration': 'طول شیفت به دقیقه',
        'minutes': 'مدت نوبت (۱۵، ۳۰، ۴۵ یا ۶۰)',
        'total': 'ظرفیت کل هر بازه',
        'share': 'درصد سهم آنلاین'
      };
      final form = await collect(context, 'شیفت کاری', fields,
          numeric: fields.keys.toSet(), initial: {'minutes': 30});
      if (form == null) return;
      final t =
          DateTime.now().toUtc().add(Duration(minutes: form.remove('delay')));
      final start = DateTime.utc(t.year, t.month, t.day, t.hour, t.minute + 1);
      final end = start.add(Duration(minutes: form.remove('duration')));
      if (!context.mounted || !await choosePools(form, form['total'])) return;
      await submit('shifts', {
        ...form,
        'start': start.toIso8601String(),
        'end': end.toIso8601String()
      });
    }

    Future<void> close(Json shift, bool emergency) async {
      final reason = await ask(
          context,
          emergency
              ? 'لغو اضطراری ${fa(shift["affected"])} نوبت'
              : 'توقف رزرو جدید با حفظ نوبت‌ها',
          numeric: false,
          hint: 'علت را ثبت کنید');
      if (reason == null || reason.isEmpty) return;
      await submit('close_shift', {
        'id': shift['id'],
        'affected': shift['affected'],
        'reason': reason,
        'emergency': emergency
      });
    }

    return ExpansionTile(title: const Text('محصولات و ظرفیت'), children: [
      if (subsidized) ...[
        TextButton(
            onPressed: () async {
              const fields = {
                'horizon': 'تعداد روزهای قابل رزرو با امروز',
                'release_hour': 'ساعت آزادسازی به وقت ایران',
                'lead_minutes': 'حداقل فاصله تا نوبت به دقیقه'
              };
              final form = await collect(context, 'تنظیم رزرو', fields,
                  numeric: fields.keys.toSet(), initial: shop['schedule']);
              if (form != null) await submit('schedule', form);
            },
            child: const Text('تنظیم رزرو')),
        if (shop['schedule']['managed'])
          TextButton(onPressed: shift, child: const Text('افزودن شیفت')),
        for (final sh in shop['shifts'])
          ListTile(
              title: Text('${when(sh["start"])} تا ${when(sh["end"])}'),
              subtitle: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                        'سهم آنلاین ${fa(sh["share"])}٪ • ${fa(sh["affected"])} نوبت'),
                    Wrap(children: [
                      TextButton(
                          onPressed: () => close(sh, false),
                          child: const Text('توقف رزرو جدید')),
                      TextButton(
                          onPressed: () => close(sh, true),
                          child: const Text('تعطیلی اضطراری'))
                    ])
                  ]))
      ],
      if (!subsidized) ...[
        SwitchListTile(
            title: const Text('پیش‌سفارش'),
            value: shop['fulfillment']['preorder'],
            onChanged: (v) =>
                submit('fulfillment', {...shop['fulfillment'], 'preorder': v})),
        TextButton(
            onPressed: () async {
              final bounds = shop['response_bounds'];
              final buffer = shop['buffer_bounds'];
              final fields = {
                'minimum': 'حداقل مبلغ کالا به تومان',
                'prepare_minutes': 'زمان آماده‌سازی به دقیقه',
                'buffer_minutes': 'حاشیه زمانی از ${buffer[0]} تا ${buffer[1]}',
                'response_minutes': 'مهلت پاسخ از ${bounds[0]} تا ${bounds[1]}'
              };
              final form = await collect(
                  context, 'مبلغ و زمان‌بندی به دقیقه', fields,
                  numeric: fields.keys.toSet(), initial: shop['fulfillment']);
              if (form != null)
                await submit('fulfillment',
                    {...form, 'preorder': shop['fulfillment']['preorder']});
            },
            child: const Text('زمان آماده‌سازی و پاسخ')),
        SwitchListTile(
            title: const Text('موجودی مشترک حضوری و آنلاین'),
            subtitle: const Text('فقط برای پخت‌های جدید'),
            value: shop['shared_stock'] == true,
            onChanged: (v) => submit('inventory_mode', {'shared': v})),
        for (final b in shop['batches'] ?? [])
          ExpansionTile(
              title: Text('${b["product__name"]} • پخت ${when(b["baked"])}'),
              subtitle: Text(
                  '${b["shared"] ? "مشترک" : "آنلاین"} ${fa(b["available"])} • حضوری جدا ${fa(b["walk_in"])} • فروش حضوری ${fa(b["sold"])}'),
              children: [
                Text('مهلت تازگی • ${when(b["fresh_until"])}'),
                Wrap(children: [
                  for (final entry in {
                    'sale': 'فروش حضوری',
                    if (!b['shared']) 'to_online': 'انتقال به آنلاین',
                    if (!b['shared']) 'to_walk_in': 'انتقال به حضوری'
                  }.entries)
                    TextButton(
                        onPressed: () => inventory(b, entry.key, entry.value),
                        child: Text(entry.value))
                ])
              ]),
        TextButton(
            onPressed: production, child: const Text('افزودن شیفت تولید')),
        if (shop['privacy'] != null)
          TextButton(
              onPressed: () => editPrivacy(context, shop, submit),
              child: const Text('حریم خصوصی و محل دریافت')),
        if (shop['coverage'] != null)
          TextButton(
              onPressed: () => editCoverage(context, shop['coverage'], submit),
              child: const Text('استان و تعرفه فاصله')),
        if ((shop['coverage']?['bands'] ?? []).isNotEmpty)
          const Text(
              'ارسال شعاعی فعال است. تعرفه محله‌ها تا حذف همه بازه‌ها غیرفعال است.'),
        for (final z in shop['zones'])
          ListTile(
              title: Text(z['area']),
              subtitle: Text(money(z['fee'])),
              trailing: IconButton(
                  tooltip: 'حذف محدوده',
                  icon: const Icon(Icons.remove_circle_outline),
                  onPressed: () =>
                      submit('zones', {'area': z['area'], 'remove': true}))),
        TextButton(
            onPressed: () async {
              final data = await collect(context, 'تعرفه ارسال محله', {
                'area': 'نام محله',
                'fee': 'هزینه به تومان',
                'transport_minutes': 'زمان ارسال به دقیقه'
              }, numeric: {
                'fee',
                'transport_minutes'
              });
              if (data != null) await submit('zones', data);
            },
            child: const Text('تنظیم محدوده ارسال'))
      ],
      SwitchListTile(
          title: const Text('پذیرش درخواست جدید'),
          value: !shop['paused'],
          onChanged: (v) => submit('pause', {'paused': !v})),
      for (final p in shop['products'])
        ListTile(
            title: Text(p['name']),
            subtitle:
                Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(money(p['price'])),
              if (!subsidized && p['made_to_order'] != true)
                TextButton(
                    onPressed: () async {
                      const fields = {
                        'prepare_minutes': 'زمان اولین دسته به دقیقه',
                        'batch_size': 'تعداد در هر دسته',
                        'extra_minutes': 'زمان هر دسته بعدی (ثابت: صفر)'
                      };
                      final form = await collect(
                          context, 'آماده‌سازی موجودی آماده', fields,
                          numeric: fields.keys.toSet(),
                          initial: {
                            'prepare_minutes': p['first_minutes'] ??
                                shop['fulfillment']['prepare_minutes'],
                            'batch_size': p['batch_size'] ?? 1,
                            'extra_minutes': p['extra_minutes'] ?? 0
                          });
                      if (form != null) {
                        form['first_minutes'] = form.remove('prepare_minutes');
                        await submit('products', {'id': p['id'], ...form});
                      }
                    },
                    child: const Text('زمان آماده‌سازی این نان')),
              if (!subsidized && shop['fulfillment']['preorder'])
                TextButton(
                    onPressed: () => recipe(p),
                    child: const Text('تنظیم پخت سفارشی')),
              if (p['made_to_order'] == true)
                TextButton(
                    onPressed: () => submit(
                        'products', {'id': p['id'], 'made_to_order': false}),
                    child: const Text('بازگشت به موجودی آماده'))
            ]),
            onTap: () => product(p),
            trailing: Row(mainAxisSize: MainAxisSize.min, children: [
              if (!subsidized && p['active'] && p['made_to_order'] != true)
                IconButton(
                    tooltip: 'ثبت پخت تازه',
                    onPressed: () => batch(p),
                    icon: const Icon(Icons.add_box_outlined)),
              IconButton(
                  tooltip: p['active'] ? 'توقف فروش' : 'فعال‌سازی',
                  onPressed: () => submit(
                      'products', {'id': p['id'], 'active': !p['active']}),
                  icon: Icon(
                      p['active'] ? Icons.visibility : Icons.visibility_off))
            ])),
      Wrap(children: [
        TextButton(onPressed: () => product(), child: const Text('افزودن نان')),
        if (subsidized && !shop['schedule']['managed'])
          TextButton(onPressed: window, child: const Text('بازه جدید'))
      ])
    ]);
  }
}

typedef LocationSubmit = Future<void> Function(String, Json);

Future<bool> confirmPublic(BuildContext context, String preview) async =>
    await showDialog<bool>(
        context: context,
        builder: (c) => AlertDialog(
                title: const Text('هشدار انتشار عمومی'),
                content: SingleChildScrollView(
                    child: Text(
                        'نشانی دقیق و مختصات ثبت‌شده برای همه قابل مشاهده خواهد بود.\n$preview')),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(c, false),
                      child: const Text('بازگشت')),
                  FilledButton(
                      onPressed: () => Navigator.pop(c, true),
                      child: const Text('انتشار عمومی'))
                ])) ??
    false;

Future<void> editPrivacy(
    BuildContext context, Json shop, LocationSubmit submit) async {
  final Json info = shop['privacy'];
  String level = info['visibility'], separate = info['separate_pickup'];
  String home = info['pickup'];
  bool pickup = info['pickup_enabled'];
  String preview() {
    final point = shop['coverage'];
    return [
      info['city'],
      if (level != 'A') info['area'],
      if (level == 'D') home,
      if (level == 'D' && point?['latitude'] != null)
        '${point["latitude"]}, ${point["longitude"]}'
    ].join(' • ');
  }

  final choice = await showDialog<String>(
      context: context,
      builder: (c) => StatefulBuilder(builder: (c, update) {
            final invalid = home.isEmpty ||
                pickup &&
                    (level == 'A' || level == 'B') &&
                    (separate.isEmpty || separate == home);
            return AlertDialog(
                title: const Text('حریم خصوصی'),
                content: SingleChildScrollView(
                    child: Column(mainAxisSize: MainAxisSize.min, children: [
                  for (final entry in {
                    'A': 'فقط شهر',
                    'B': 'شهر و محله',
                    'C': 'نشانی دقیق پس از پذیرش حضوری',
                    'D': 'نشانی و مختصات عمومی'
                  }.entries)
                    ListTile(
                        selected: entry.key == level,
                        leading: Icon(entry.key == level
                            ? Icons.check_circle
                            : Icons.circle_outlined),
                        title: Text(entry.value),
                        onTap: () => update(() => level = entry.key)),
                  TextFormField(
                      initialValue: home,
                      decoration:
                          const InputDecoration(labelText: 'نشانی اصلی دریافت'),
                      onChanged: (v) => update(() => home = v.trim())),
                  Text('نمای عمومی • ${preview()}'),
                  SwitchListTile(
                      title: const Text('دریافت حضوری'),
                      value: pickup,
                      onChanged: (v) => update(() => pickup = v)),
                  TextFormField(
                      initialValue: separate,
                      decoration: const InputDecoration(
                          labelText: 'محل دریافت جداگانه'),
                      onChanged: (v) => update(() => separate = v.trim())),
                  if (home.isEmpty)
                    const Text('نشانی اصلی را وارد کنید.')
                  else if (invalid)
                    const Text(
                        'برای این سطح محل جداگانه وارد کنید یا دریافت حضوری را ببندید.'),
                  if (pickup)
                    Text(
                        'محل دریافت سفارش‌های جدید • ${separate.isEmpty ? home : separate}'),
                  TextButton(
                      onPressed: () => Navigator.pop(c, 'hide'),
                      child:
                          const Text('پنهان‌سازی اضطراری و توقف دریافت حضوری'))
                ])),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(c),
                      child: const Text('بازگشت')),
                  FilledButton(
                      onPressed:
                          invalid ? null : () => Navigator.pop(c, 'save'),
                      child: const Text('ذخیره'))
                ]);
          }));
  if (choice == null || !context.mounted) return;
  final emergency = choice == 'hide';
  final publish = level == 'D' && !emergency;
  if (publish && !await confirmPublic(context, preview())) return;
  if (!context.mounted) return;
  await submit('privacy', {
    if (!emergency) 'pickup': home,
    'visibility': emergency ? 'A' : level,
    'pickup_enabled': pickup && !emergency,
    'separate_pickup': separate,
    'emergency': emergency,
    'confirm': publish
  });
}

Future<void> editCoverage(
    BuildContext context, Json info, LocationSubmit submit) async {
  final origin = await collect(
      context,
      'مبدأ ارسال',
      {
        'province': 'استان',
        'latitude': 'عرض جغرافیایی',
        'longitude': 'طول جغرافیایی'
      },
      initial: info);
  if (origin == null || !context.mounted) return;
  final bands = List<Json>.from(info['bands']);
  final save = await showDialog<bool>(
      context: context,
      builder: (c) => StatefulBuilder(
          builder: (c, update) => AlertDialog(
                  title: const Text('شعاع ارسال با فاصله مستقیم'),
                  content: SingleChildScrollView(
                      child: Column(mainAxisSize: MainAxisSize.min, children: [
                    if (bands.isEmpty)
                      const Text('بدون بازه، تعرفه محله‌ها اعمال می‌شود.'),
                    for (final b in bands)
                      ListTile(
                          title: Text(
                              'تا ${fa(b["km"])} کیلومتر • ${money(b["fee"])}'),
                          subtitle: Text('${fa(b["transport_minutes"])} دقیقه'),
                          trailing: IconButton(
                              tooltip: 'حذف بازه',
                              icon: const Icon(Icons.remove_circle_outline),
                              onPressed: () => update(() => bands.remove(b)))),
                    TextButton(
                        onPressed: () async {
                          final b = await collect(c, 'بازه ارسال', {
                            'km': 'تا چند کیلومتر',
                            'fee': 'کرایه به تومان',
                            'minutes': 'زمان ارسال به دقیقه'
                          }, numeric: {
                            'fee',
                            'minutes'
                          });
                          if (b == null || !c.mounted) return;
                          update(() {
                            bands.removeWhere((old) => old['km'] == b['km']);
                            bands.add({
                              'km': b['km'],
                              'fee': b['fee'],
                              'transport_minutes': b['minutes']
                            });
                            bands.sort((a, b) => a['km'].compareTo(b['km']));
                          });
                        },
                        child: const Text('افزودن یا جایگزینی بازه')),
                    if (bands.isNotEmpty && origin['latitude'] == null)
                      const Text('برای ارسال شعاعی، مختصات مبدأ را وارد کنید.')
                  ])),
                  actions: [
                    TextButton(
                        onPressed: () => Navigator.pop(c),
                        child: const Text('بازگشت')),
                    FilledButton(
                        onPressed:
                            bands.isNotEmpty && origin['latitude'] == null
                                ? null
                                : () => Navigator.pop(c, true),
                        child: const Text('ذخیره'))
                  ])));
  if (save != true || !context.mounted) return;
  final publish = info['public'] == true;
  if (publish &&
      !await confirmPublic(
          context,
          origin['latitude'] == null
              ? 'بدون مختصات'
              : '${origin["latitude"]}, ${origin["longitude"]}')) return;
  if (context.mounted)
    await submit('coverage', {...origin, 'bands': bands, 'confirm': publish});
}
