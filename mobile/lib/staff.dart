import 'package:material_ui/material_ui.dart';
import 'api.dart';
import 'ui.dart';

typedef StaffAction = Future<void> Function(String, int, Json);

String roleName(String role) => role == 'owner'
    ? 'مالک'
    : role == 'manager'
        ? 'مدیر'
        : 'اپراتور';

class StaffInbox extends StatelessWidget {
  final Json data;
  final StaffAction send;
  const StaffInbox(this.data, this.send, {super.key});
  @override
  Widget build(BuildContext context) => ExpansionTile(
          title: Text('دعوت‌ها و همکاری‌ها (${fa(data["incoming"].length)})'),
          children: [
            for (final i in data['incoming'])
              ListTile(
                  title:
                      Text('${i["business__name"]} • ${roleName(i["role"])}'),
                  subtitle: Wrap(children: [
                    TextButton(
                        onPressed: () => send('accept', i['id'], {}),
                        child: const Text('پذیرش')),
                    TextButton(
                        onPressed: () => send('decline', i['id'], {}),
                        child: const Text('رد دعوت'))
                  ])),
            for (final i in data['sent'])
              ListTile(
                  title: Text('${i["business__name"]} • ${fa(i["phone"])}'),
                  trailing: TextButton(
                      onPressed: () => send('withdraw', i['id'], {}),
                      child: const Text('لغو دعوت'))),
            for (final e in data['events'])
              ListTile(
                  title: Text(
                      '${e["business__name"]} • ${e["action"] == "joined" ? "آغاز همکاری" : "پایان همکاری"}'),
                  subtitle: Text(when(e["at"])))
          ]);
}

class Team extends StatelessWidget {
  final Json shop;
  final StaffAction send;
  const Team(this.shop, this.send, {super.key});

  Future<void> end(BuildContext context, int id) async {
    final ok = await showDialog<bool>(
        context: context,
        builder: (c) => AlertDialog(
                title: const Text('پایان همکاری و قطع دسترسی؟'),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(c, false),
                      child: const Text('بازگشت')),
                  FilledButton(
                      onPressed: () => Navigator.pop(c, true),
                      child: const Text('پایان همکاری'))
                ]));
    if (ok == true) await send('end', id, {});
  }

  @override
  Widget build(BuildContext context) => ExpansionTile(
          title: Text('همکاران • ${roleName(shop["role"])}'),
          children: [
            if (shop['role'] == 'owner') ...[
              for (final m in shop['staff'])
                ListTile(
                    title: Text('${m["name"]} • ${fa(m["phone"])}'),
                    subtitle: Text(roleName(m["role"])),
                    trailing: TextButton(
                        onPressed: () => end(context, m['id']),
                        child: const Text('قطع دسترسی'))),
              for (final role in ['operator', 'manager'])
                TextButton(
                    onPressed: () async {
                      final phone =
                          await ask(context, 'شماره موبایل ${roleName(role)}');
                      if (phone != null)
                        await send('invite', shop['business'],
                            {'phone': phone, 'role': role});
                    },
                    child: Text('دعوت ${roleName(role)}'))
            ] else
              TextButton(
                  onPressed: () => end(context, shop['membership']),
                  child: const Text('خروج از همکاری'))
          ]);
}

class Assignment extends StatelessWidget {
  final Json order, shop;
  final StaffAction send;
  const Assignment(this.order, this.shop, this.send, {super.key});
  @override
  Widget build(BuildContext context) => PopupMenuButton<int>(
      onSelected: (id) =>
          send('assign', order['id'], {'operator': id == 0 ? null : id}),
      itemBuilder: (_) => [
            const PopupMenuItem(value: 0, child: Text('حذف تخصیص')),
            for (final m in shop['staff'])
              if (m['role'] == 'operator')
                PopupMenuItem<int>(
                    value: m['id'],
                    child: Text('${m["name"]} • ${fa(m["id"])}'))
          ],
      child: Padding(
          padding: const EdgeInsets.all(12),
          child: Text(
              'تعیین اپراتور • ${fa(order["operator"] ?? "بدون تخصیص")}')));
}
