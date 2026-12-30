import 'package:material_ui/material_ui.dart';
import 'package:mobile_scanner/mobile_scanner.dart';
import 'ui.dart';

Future<String?> handoverCode(BuildContext context) async {
  final camera = await showDialog<bool>(
      context: context,
      builder: (c) =>
          SimpleDialog(title: const Text('تأیید کد مشتری'), children: [
            SimpleDialogOption(
                onPressed: () => Navigator.pop(c, true),
                child: const Text('اسکن کد QR')),
            SimpleDialogOption(
                onPressed: () => Navigator.pop(c, false),
                child: const Text('ورود کد شش رقمی')),
          ]));
  if (camera == null || !context.mounted) return null;
  if (!camera) return ask(context, 'کد شش رقمی مشتری');
  bool done = false;
  return Navigator.of(context).push<String>(MaterialPageRoute(
      builder: (c) => Scaffold(
          appBar: AppBar(title: const Text('اسکن کد مشتری')),
          body: SafeArea(
              child: Column(children: [
            Expanded(
                child: MobileScanner(
                    onDetect: (capture) {
                      for (final entry in capture.barcodes) {
                        final value = entry.rawValue;
                        if (!done &&
                            value != null &&
                            RegExp(r'^[0-9]{6}$').hasMatch(value) &&
                            c.mounted &&
                            ModalRoute.of(c)?.isCurrent == true) {
                          done = true;
                          Navigator.pop(c, value);
                          return;
                        }
                      }
                    },
                    errorBuilder: (c, error) => const Center(
                        child: Text(
                            'دوربین در دسترس نیست. کد را دستی وارد کنید.')))),
            TextButton(
                onPressed: () async {
                  final manual = await ask(c, 'کد شش رقمی مشتری');
                  if (c.mounted && manual != null && !done) {
                    done = true;
                    Navigator.pop(c, manual);
                  }
                },
                child: const Text('ورود دستی'))
          ])))));
}
