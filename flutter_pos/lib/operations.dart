import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';

import 'main.dart';
import 'models.dart';
import 'store.dart';
import 'widgets.dart';

class SalesView extends StatelessWidget {
  const SalesView({super.key, required this.store});
  final PosStore store;
  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Padding(
        padding: const EdgeInsets.all(24),
        child: Row(
          children: [
            Expanded(
              child: Text(
                store.tr('Sales history', 'বিক্রির ইতিহাস'),
                style: const TextStyle(
                  fontSize: 27,
                  fontWeight: FontWeight.w800,
                ),
              ),
            ),
            IconButton(
              onPressed: () async {
                try {
                  await store.loadSales();
                } catch (e) {
                  if (context.mounted) toast(context, e);
                }
              },
              icon: const Icon(Icons.refresh),
            ),
          ],
        ),
      ),
      Expanded(
        child: store.sales.isEmpty
            ? emptyState(
                Icons.receipt_long_outlined,
                'No sales yet',
                'Your submitted invoices will appear here.',
              )
            : ListView.separated(
                padding: const EdgeInsets.symmetric(horizontal: 20),
                itemCount: store.sales.length,
                separatorBuilder: (_, _) => const SizedBox(height: 10),
                itemBuilder: (context, i) {
                  final sale = store.sales[i];
                  return Card(
                    elevation: 0,
                    color: Colors.white,
                    child: ListTile(
                      contentPadding: const EdgeInsets.all(16),
                      leading: const CircleAvatar(
                        backgroundColor: canvas,
                        child: Icon(Icons.receipt_long_outlined, color: teal),
                      ),
                      title: Text(
                        '${sale['name']}',
                        style: const TextStyle(
                          fontWeight: FontWeight.w700,
                          fontSize: 13,
                        ),
                      ),
                      subtitle: Text(
                        '${sale['customer_name'] ?? sale['customer']}\n${sale['posting_date']}',
                      ),
                      isThreeLine: true,
                      trailing: Text(
                        '${store.currency}\n${money(amount(sale['grand_total']))}',
                        textAlign: TextAlign.end,
                        style: const TextStyle(fontWeight: FontWeight.w800),
                      ),
                      onTap: () async {
                        try {
                          final doc = store.demo
                              ? sale
                              : Json.from(
                                  await store.api!.call(
                                    'invoice',
                                    data: {'name': sale['name']},
                                  ),
                                );
                          if (context.mounted) showReceipt(context, store, doc);
                        } catch (e) {
                          if (context.mounted) toast(context, e);
                        }
                      },
                    ),
                  );
                },
              ),
      ),
    ],
  );
}

class SyncView extends StatefulWidget {
  const SyncView({super.key, required this.store});
  final PosStore store;
  @override
  State<SyncView> createState() => _SyncViewState();
}

class _SyncViewState extends State<SyncView> {
  bool busy = false;
  @override
  Widget build(BuildContext context) {
    final s = widget.store;
    return ListView(
      padding: const EdgeInsets.all(24),
      children: [
        Text(
          s.tr('Sync & drafts', 'সিঙ্ক ও ড্রাফট'),
          style: const TextStyle(fontSize: 27, fontWeight: FontWeight.w800),
        ),
        const SizedBox(height: 8),
        const Text(
          'Review requests and resume held sales here.',
          style: TextStyle(color: muted),
        ),
        const SizedBox(height: 24),
        FilledButton.icon(
          onPressed: busy
              ? null
              : () async {
                  setState(() => busy = true);
                  try {
                    await s.sync();
                    if (context.mounted) {
                      toast(
                        context,
                        'Sync finished. Review any requests that need attention.',
                      );
                    }
                  } catch (e) {
                    if (context.mounted) toast(context, e);
                  } finally {
                    if (mounted) setState(() => busy = false);
                  }
                },
          icon: const Icon(Icons.sync),
          label: Text(
            busy ? 'Syncing…' : 'Sync ${s.outbox.length} pending requests',
          ),
        ),
        const SizedBox(height: 24),
        const Text(
          'PENDING REQUESTS',
          style: TextStyle(color: muted, fontSize: 11, letterSpacing: 1.2),
        ),
        const SizedBox(height: 10),
        if (s.outbox.isEmpty)
          const ListTile(
            leading: Icon(Icons.check_circle_outline, color: teal),
            title: Text('Everything is up to date'),
            subtitle: Text('No requests waiting to be sent.'),
          ),
        for (final entry in s.outbox)
          Card(
            elevation: 0,
            child: ListTile(
              isThreeLine: true,
              leading: Icon(
                entry['status'] == 'review'
                    ? Icons.error_outline
                    : Icons.schedule,
                color: entry['status'] == 'review' ? Colors.orange : teal,
              ),
              title: Text(
                entry['status'] == 'review'
                    ? 'Needs review'
                    : 'Awaiting ERPNext acceptance',
              ),
              subtitle: Text(
                '${entry['request_id']}\n${entry['error'] == '' ? entry['at'] : entry['error']}',
              ),
              trailing: entry['status'] == 'review'
                  ? TextButton(
                      onPressed: () async {
                        entry['status'] = 'pending';
                        await s.persist();
                        s.changed();
                      },
                      child: const Text('Retry'),
                    )
                  : null,
            ),
          ),
        const SizedBox(height: 28),
        const Text(
          'HELD SALES',
          style: TextStyle(color: muted, fontSize: 11, letterSpacing: 1.2),
        ),
        const SizedBox(height: 10),
        if (s.held.isEmpty)
          const ListTile(
            leading: Icon(Icons.pause_circle_outline, color: muted),
            title: Text('No held sales'),
            subtitle: Text('Pause a cart to serve another customer.'),
          ),
        for (final draft in s.held)
          Card(
            elevation: 0,
            child: ListTile(
              leading: const Icon(Icons.shopping_bag_outlined, color: teal),
              title: Text('${draft['customer_label']}'),
              subtitle: Text(
                '${(draft['items'] as List).length} medicines · ${DateFormat.MMMd().add_Hm().format(DateTime.parse(draft['at']))}',
              ),
              trailing: TextButton(
                onPressed: () async {
                  await s.resume(draft);
                  if (context.mounted) {
                    toast(context, 'Cart restored. Open Sell to continue.');
                  }
                },
                child: const Text('Resume'),
              ),
            ),
          ),
      ],
    );
  }
}

Future<void> shiftDialog(
  BuildContext context,
  PosStore s, {
  bool closing = false,
}) async {
  if (closing && (s.outbox.isNotEmpty || s.cart.isNotEmpty)) {
    toast(
      context,
      'Sync pending requests and hold or complete the current cart before closing.',
    );
    return;
  }
  Json? summary;
  if (closing && !s.demo) {
    try {
      summary = Json.from(
        await s.api!.call(
          'shift_summary',
          data: {'profile': s.profile!['name']},
        ),
      );
    } catch (e) {
      if (context.mounted) toast(context, e);
      return;
    }
  }
  if (!context.mounted) return;
  final fields = {
    for (final mode in s.paymentModes)
      mode: TextEditingController(text: closing ? '' : '0'),
  };
  final expected = {
    for (final row in summary?['payments'] ?? [])
      '${row['mode_of_payment']}': amount(row['expected_amount']),
  };
  bool busy = false;
  String? error;
  await showDialog(
    context: context,
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, setState) => AlertDialog(
        title: Text(closing ? 'Close & reconcile shift' : 'Open your shift'),
        content: SizedBox(
          width: 360,
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  closing
                      ? 'Enter actual balances. ERPNext records any difference.'
                      : 'Count the opening balance for each payment method.',
                  style: const TextStyle(color: muted),
                ),
                const SizedBox(height: 20),
                for (final field in fields.entries)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 12),
                    child: TextField(
                      controller: field.value,
                      keyboardType: const TextInputType.numberWithOptions(
                        decimal: true,
                      ),
                      decoration: InputDecoration(
                        labelText: field.key,
                        helperText: closing
                            ? 'Expected ${money(expected[field.key] ?? 0)}'
                            : null,
                      ),
                    ),
                  ),
                if (error != null)
                  Text(error!, style: const TextStyle(color: Colors.red)),
              ],
            ),
          ),
        ),
        actions: [
          TextButton(
            onPressed: busy ? null : () => Navigator.pop(ctx),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: busy
                ? null
                : () async {
                    setState(() => busy = true);
                    try {
                      final balances = <String, dynamic>{};
                      for (final entry in fields.entries) {
                        final n = double.tryParse(entry.value.text);
                        if (n == null || !n.isFinite || n < 0) {
                          throw Exception('Enter valid balance amounts.');
                        }
                        balances[entry.key] = n;
                      }
                      if (closing) {
                        if (!s.demo) {
                          await s.api!.call(
                            'close_shift',
                            data: {
                              'profile': s.profile!['name'],
                              'balances': balances,
                            },
                            post: true,
                          );
                        }
                        s.profile!['opening_entry'] = null;
                        s.changed();
                      } else {
                        await s.openShift(balances);
                      }
                      if (ctx.mounted) Navigator.pop(ctx);
                    } catch (e) {
                      if (ctx.mounted) {
                        setState(() {
                          error = cleanError(e);
                          busy = false;
                        });
                      }
                    }
                  },
            child: Text(
              busy
                  ? 'Saving…'
                  : closing
                  ? 'Close shift'
                  : 'Open shift',
            ),
          ),
        ],
      ),
    ),
  );
}

Future<void> showReceipt(
  BuildContext context,
  PosStore s,
  Json invoice,
) => showModalBottomSheet(
  context: context,
  isScrollControlled: true,
  useSafeArea: true,
  showDragHandle: true,
  builder: (ctx) => Padding(
    padding: const EdgeInsets.fromLTRB(24, 0, 24, 24),
    child: ConstrainedBox(
      constraints: BoxConstraints(
        maxHeight: MediaQuery.sizeOf(ctx).height * .85,
      ),
      child: SingleChildScrollView(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Icon(Icons.check_circle_rounded, color: teal, size: 48),
            const SizedBox(height: 12),
            Text(
              s.demo ? 'Demo sale complete' : 'Sale complete',
              textAlign: TextAlign.center,
              style: const TextStyle(fontSize: 25, fontWeight: FontWeight.w800),
            ),
            const SizedBox(height: 6),
            Text(
              '${invoice['name']}',
              textAlign: TextAlign.center,
              style: const TextStyle(color: muted),
            ),
            const SizedBox(height: 24),
            Text(
              '${invoice['customer_name'] ?? invoice['customer']}',
              style: const TextStyle(fontWeight: FontWeight.w600),
            ),
            Text(
              '${invoice['posting_date']}',
              style: const TextStyle(color: muted, fontSize: 12),
            ),
            const Divider(height: 28),
            for (final line in invoice['items'] ?? [])
              Padding(
                padding: const EdgeInsets.only(bottom: 14),
                child: Row(
                  children: [
                    Expanded(
                      child: Text(
                        '${line['item_name']}\n${line['qty']} × ${money(amount(line['rate']))}',
                        style: const TextStyle(fontSize: 13),
                      ),
                    ),
                    Text(
                      money(amount(line['amount'])),
                      style: const TextStyle(fontWeight: FontWeight.w700),
                    ),
                  ],
                ),
              ),
            const Divider(),
            Row(
              children: [
                const Text(
                  'Total',
                  style: TextStyle(fontWeight: FontWeight.w700),
                ),
                const Spacer(),
                Text(
                  '${invoice['currency'] ?? s.currency} ${money(amount(invoice['grand_total']))}',
                  style: const TextStyle(
                    fontSize: 23,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ],
            ),
            if (amount(invoice['outstanding_amount']) > 0)
              Padding(
                padding: const EdgeInsets.only(top: 10),
                child: Text(
                  'Due: ${money(amount(invoice['outstanding_amount']))}',
                  style: const TextStyle(color: Colors.orange),
                ),
              ),
            const SizedBox(height: 24),
            FilledButton.icon(
              onPressed: () async {
                try {
                  await printReceipt(s, invoice);
                } catch (e) {
                  if (ctx.mounted) toast(ctx, e);
                }
              },
              icon: const Icon(Icons.print_outlined),
              label: const Text('Print / save receipt'),
            ),
            const SizedBox(height: 10),
            OutlinedButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('Back to counter'),
            ),
          ],
        ),
      ),
    ),
  ),
);

Future<void> printReceipt(PosStore s, Json invoice) async {
  final document = pw.Document();
  final font = await PdfGoogleFonts.notoSansBengaliRegular();
  document.addPage(
    pw.MultiPage(
      pageFormat: PdfPageFormat(
        80 * PdfPageFormat.mm,
        297 * PdfPageFormat.mm,
        marginAll: 5 * PdfPageFormat.mm,
      ),
      theme: pw.ThemeData.withFont(base: font, bold: font),
      build: (_) => [
        pw.Text(
          '${s.profile?['company']}',
          style: const pw.TextStyle(fontSize: 15),
        ),
        if (s.demo) pw.Text('DEMO RECEIPT'),
        pw.Text('${invoice['name']}', style: const pw.TextStyle(fontSize: 9)),
        pw.Text('${invoice['posting_date']}'),
        pw.Text('${invoice['customer_name'] ?? invoice['customer']}'),
        pw.Divider(),
        for (final line in invoice['items'] ?? [])
          pw.Padding(
            padding: const pw.EdgeInsets.only(bottom: 8),
            child: pw.Column(
              crossAxisAlignment: pw.CrossAxisAlignment.start,
              children: [
                pw.Text('${line['item_name']}'),
                pw.Text(
                  'Batch: ${line['batch_no'] ?? "—"}',
                  style: const pw.TextStyle(fontSize: 8),
                ),
                pw.Row(
                  mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                  children: [
                    pw.Text('${line['qty']} x ${money(amount(line['rate']))}'),
                    pw.Text(money(amount(line['amount']))),
                  ],
                ),
              ],
            ),
          ),
        pw.Divider(),
        pw.Text(
          'Total: ${invoice['currency'] ?? s.currency} ${money(amount(invoice['grand_total']))}',
        ),
        pw.Text('Due: ${money(amount(invoice['outstanding_amount']))}'),
        pw.SizedBox(height: 12),
        pw.Text(
          'Thank you. Take care.',
          style: const pw.TextStyle(fontSize: 9),
        ),
      ],
    ),
  );
  await Printing.layoutPdf(
    onLayout: (_) => document.save(),
    name: '${invoice['name']}.pdf',
  );
}
