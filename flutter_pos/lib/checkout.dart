import 'dart:async';

import 'package:flutter/material.dart';

import 'main.dart';
import 'models.dart';
import 'store.dart';
import 'widgets.dart';
import 'operations.dart';

Future<void> editLine(BuildContext context, PosStore s, CartLine line) async {
  final qty = TextEditingController(text: '${line.qty}');
  final discount = TextEditingController(text: '${line.discount}');
  Json? selectedBatch = line.batch;
  final batches = (line.product['batches'] as List? ?? [])
      .map((b) => Json.from(b))
      .toList();
  await showDialog(
    context: context,
    builder: (ctx) => AlertDialog(
      title: Text('${line.product['item_name']}'),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (batches.isNotEmpty) ...[
            DropdownButtonFormField<String>(
              initialValue: selectedBatch?['batch_no'],
              isExpanded: true,
              decoration: const InputDecoration(
                labelText: 'Batch · change only if needed',
              ),
              items: batches
                  .map(
                    (b) => DropdownMenuItem(
                      value: '${b['batch_no']}',
                      child: Text(
                        '${b['batch_no']} · Exp ${b['expiry_date'] ?? '—'}',
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(fontSize: 12),
                      ),
                    ),
                  )
                  .toList(),
              onChanged: (value) => selectedBatch = batches.firstWhere(
                (b) => b['batch_no'] == value,
              ),
            ),
            const SizedBox(height: 14),
          ],
          TextField(
            controller: qty,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            decoration: InputDecoration(
              labelText: 'Quantity · ${line.available} available',
            ),
          ),
          if (s.profile?['allow_discount_change'] == 1) ...[
            const SizedBox(height: 16),
            TextField(
              controller: discount,
              keyboardType: const TextInputType.numberWithOptions(
                decimal: true,
              ),
              decoration: const InputDecoration(labelText: 'Discount %'),
            ),
          ],
        ],
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(ctx),
          child: const Text('Cancel'),
        ),
        FilledButton(
          onPressed: () {
            try {
              s.replaceBatch(
                line,
                selectedBatch,
                double.parse(qty.text),
                double.parse(discount.text),
              );
              Navigator.pop(ctx);
            } catch (e) {
              toast(context, e);
            }
          },
          child: const Text('Update'),
        ),
      ],
    ),
  );
}

class CustomerSheet extends StatefulWidget {
  const CustomerSheet({super.key, required this.store});
  final PosStore store;
  @override
  State<CustomerSheet> createState() => _CustomerSheetState();
}

class _CustomerSheetState extends State<CustomerSheet> {
  List<Json> rows = [];
  String? error;
  Timer? timer;
  int generation = 0;
  @override
  void initState() {
    super.initState();
    find('');
  }

  @override
  void dispose() {
    timer?.cancel();
    super.dispose();
  }

  Future<void> find(String value) async {
    final current = ++generation;
    try {
      final result = widget.store.demo
          ? [
              {
                'name': 'CUST-001',
                'customer_name': 'Rahim Ahmed',
                'mobile_no': '01700 000000',
              },
            ]
          : await widget.store.api!.call('customers', data: {'search': value});
      if (mounted && current == generation) {
        setState(() {
          rows = (result as List).map((p) => Json.from(p)).toList();
          error = null;
        });
      }
    } catch (e) {
      if (mounted) setState(() => error = cleanError(e));
    }
  }

  void select(String name, String label) {
    final s = widget.store;
    s.customer = name;
    s.customerLabel = label;
    s.checkoutId = null;
    s.persist();
    s.changed();
    Navigator.pop(context);
  }

  @override
  Widget build(BuildContext context) => Padding(
    padding: EdgeInsets.fromLTRB(
      20,
      0,
      20,
      MediaQuery.viewInsetsOf(context).bottom + 20,
    ),
    child: SizedBox(
      height: MediaQuery.sizeOf(context).height * .65,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            'Choose customer',
            style: TextStyle(fontSize: 23, fontWeight: FontWeight.w800),
          ),
          const SizedBox(height: 16),
          TextField(
            autofocus: true,
            decoration: const InputDecoration(
              hintText: 'Search name or phone',
              prefixIcon: Icon(Icons.search),
            ),
            onChanged: (v) {
              timer?.cancel();
              timer = Timer(const Duration(milliseconds: 300), () => find(v));
            },
          ),
          const SizedBox(height: 12),
          ListTile(
            leading: const Icon(Icons.person_outline),
            title: const Text('Walk-in customer'),
            onTap: () =>
                select(widget.store.profile!['customer'], 'Walk-in Customer'),
          ),
          const Divider(),
          if (error != null)
            Text(error!, style: const TextStyle(color: Colors.red)),
          Expanded(
            child: ListView.builder(
              itemCount: rows.length,
              itemBuilder: (_, i) => ListTile(
                leading: const CircleAvatar(
                  backgroundColor: canvas,
                  child: Icon(Icons.person_outline, color: teal),
                ),
                title: Text('${rows[i]['customer_name']}'),
                subtitle: Text('${rows[i]['mobile_no'] ?? rows[i]['name']}'),
                onTap: () => select(rows[i]['name'], rows[i]['customer_name']),
              ),
            ),
          ),
        ],
      ),
    ),
  );
}

class CheckoutSheet extends StatefulWidget {
  const CheckoutSheet({
    super.key,
    required this.store,
    this.fastResult = false,
    this.initialPatient = '',
    this.initialDoctor = '',
    this.initialVerified = false,
    this.onCompleted,
  });
  final PosStore store;
  final bool fastResult, initialVerified;
  final String initialPatient, initialDoctor;
  final ValueChanged<Json>? onCompleted;
  @override
  State<CheckoutSheet> createState() => _CheckoutSheetState();
}

class _CheckoutSheetState extends State<CheckoutSheet> {
  final Map<String, TextEditingController> payments = {};
  final received = TextEditingController();
  final patient = TextEditingController();
  final doctor = TextEditingController();
  bool verify = false, busy = false;
  String? error;
  Json? quote;
  PosStore get s => widget.store;
  bool get needsRx =>
      s.cart.any((c) => c.product['medicine_category'] != 'otc');
  double get total => amount(quote?['grand_total'] ?? s.subtotal);
  double get paid => payments.values.fold(0, (sum, c) => sum + amount(c.text));
  @override
  void initState() {
    super.initState();
    patient.text = widget.initialPatient;
    doctor.text = widget.initialDoctor;
    verify = widget.initialVerified;
    for (final mode in s.paymentModes) {
      payments[mode] = TextEditingController();
    }
    if (payments.isNotEmpty) {
      payments.values.first.text = s.subtotal.toStringAsFixed(2);
    }
    getQuote();
  }

  Future<void> getQuote() async {
    if (s.demo) return;
    try {
      final result = await s.api!.call(
        'quote',
        data: {
          'profile': s.profile!['name'],
          'payload': {
            'customer': s.customer,
            'items': s.cart.map((c) => c.toApi()).toList(),
            'payments': [],
          },
        },
        post: true,
      );
      if (mounted) {
        setState(() {
          quote = Json.from(result);
          if (payments.isNotEmpty) {
            payments.values.first.text = total.toStringAsFixed(2);
          }
        });
      }
    } catch (e) {
      if (mounted) setState(() => error = cleanError(e));
    }
  }

  @override
  void dispose() {
    for (final p in payments.values) {
      p.dispose();
    }
    received.dispose();
    patient.dispose();
    doctor.dispose();
    super.dispose();
  }

  Future<void> submit() async {
    if (busy) return;
    if (paid > total + .01 ||
        payments.values.any(
          (c) =>
              c.text.isNotEmpty &&
              (double.tryParse(c.text) == null ||
                  amount(c.text) < 0 ||
                  !amount(c.text).isFinite),
        )) {
      setState(
        () => error = 'Enter valid payment amounts up to the invoice total.',
      );
      return;
    }
    if (needsRx && (!verify || !s.pharmacist)) {
      setState(
        () => error = 'A pharmacist must sign in and verify these medicines.',
      );
      return;
    }
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final result = await s.checkout(
        payments.entries
            .map(
              (e) => <String, dynamic>{
                'mode_of_payment': e.key,
                'amount': amount(e.value.text),
              },
            )
            .toList(),
        verify: verify,
        patient: patient.text,
        doctor: doctor.text,
        expectedTotal: total,
      );
      if (!mounted) return;
      final navigator = Navigator.of(context);
      final parentContext = navigator.context;
      navigator.pop();
      if (widget.fastResult) {
        s.customer = s.profile?['customer'];
        s.customerLabel = s.customer ?? '';
        await s.persist();
        s.changed();
        widget.onCompleted?.call(result);
      } else if (result['queued'] == true) {
        if (parentContext.mounted) {
          toast(
            parentContext,
            'Pending request saved. Wait for ERPNext acceptance before fulfilment.',
          );
        }
      } else {
        if (parentContext.mounted) {
          await showReceipt(parentContext, s, result);
        }
      }
    } catch (e) {
      if (mounted) setState(() => error = cleanError(e));
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => Padding(
    padding: EdgeInsets.fromLTRB(
      24,
      0,
      24,
      MediaQuery.viewInsetsOf(context).bottom + 20,
    ),
    child: ConstrainedBox(
      constraints: BoxConstraints(
        maxHeight: MediaQuery.sizeOf(context).height * .88,
      ),
      child: SingleChildScrollView(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              s.tr('Complete payment', 'পেমেন্ট সম্পন্ন করুন'),
              style: const TextStyle(fontSize: 25, fontWeight: FontWeight.w800),
            ),
            const SizedBox(height: 6),
            Text(s.customerLabel, style: const TextStyle(color: muted)),
            const SizedBox(height: 24),
            Container(
              padding: const EdgeInsets.all(20),
              decoration: BoxDecoration(
                color: const Color(0xFFE8F4F0),
                borderRadius: BorderRadius.circular(16),
              ),
              child: Column(
                children: [
                  Text(
                    quote == null && !s.demo
                        ? 'Estimated total · awaiting server quote'
                        : 'Amount to pay',
                    style: const TextStyle(color: teal),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    '${s.currency} ${money(total)}',
                    style: const TextStyle(
                      fontSize: 34,
                      fontWeight: FontWeight.w800,
                      color: teal,
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 22),
            const Text(
              'PAYMENT BREAKDOWN',
              style: TextStyle(
                fontSize: 11,
                color: muted,
                letterSpacing: 1.3,
                fontWeight: FontWeight.w700,
              ),
            ),
            const SizedBox(height: 14),
            for (final entry in payments.entries)
              Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: TextField(
                  controller: entry.value,
                  keyboardType: const TextInputType.numberWithOptions(
                    decimal: true,
                  ),
                  onChanged: (_) => setState(() {}),
                  decoration: InputDecoration(
                    labelText: entry.key,
                    prefixIcon: Icon(
                      entry.key == 'Cash'
                          ? Icons.payments_outlined
                          : Icons.account_balance_wallet_outlined,
                    ),
                    suffixText: s.currency,
                  ),
                ),
              ),
            Row(
              children: [
                const Text('Remaining due', style: TextStyle(color: muted)),
                const Spacer(),
                Text(
                  money((total - paid).clamp(0, double.infinity)),
                  style: const TextStyle(fontWeight: FontWeight.w700),
                ),
              ],
            ),
            if (paid < total - .01)
              const Padding(
                padding: EdgeInsets.only(top: 8),
                child: Text(
                  'Due sales require a named customer and counter permission.',
                  style: TextStyle(color: muted, fontSize: 12),
                ),
              ),
            const SizedBox(height: 16),
            TextField(
              controller: received,
              keyboardType: const TextInputType.numberWithOptions(
                decimal: true,
              ),
              onChanged: (_) => setState(() {}),
              decoration: const InputDecoration(
                labelText: 'Cash received (optional)',
                helperText:
                    'For calculating change; not added to invoice payments.',
              ),
            ),
            const SizedBox(height: 10),
            Row(
              children: [
                const Text('Change to return', style: TextStyle(color: muted)),
                const Spacer(),
                Text(
                  money(
                    (amount(received.text) - amount(payments['Cash']?.text))
                        .clamp(0, double.infinity),
                  ),
                  style: const TextStyle(
                    fontWeight: FontWeight.w700,
                    color: teal,
                  ),
                ),
              ],
            ),
            if (needsRx) ...[
              const Divider(height: 32),
              TextField(
                controller: patient,
                decoration: const InputDecoration(labelText: 'Patient name'),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: doctor,
                decoration: const InputDecoration(labelText: 'Doctor name'),
              ),
              CheckboxListTile(
                contentPadding: EdgeInsets.zero,
                value: verify,
                onChanged: s.pharmacist
                    ? (v) => setState(() => verify = v!)
                    : null,
                title: const Text(
                  'I have verified the prescription',
                  style: TextStyle(fontSize: 14),
                ),
                subtitle: Text(
                  s.pharmacist
                      ? 'Recorded against your pharmacist account.'
                      : 'Sign in as a pharmacist to continue.',
                ),
              ),
            ],
            if (error != null)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 12),
                child: Text(
                  error!,
                  style: const TextStyle(color: Colors.red, fontSize: 13),
                ),
              ),
            const SizedBox(height: 20),
            FilledButton(
              onPressed: busy ? null : submit,
              child: busy
                  ? const SizedBox(
                      width: 22,
                      height: 22,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : Text(s.tr('Confirm sale', 'বিক্রি নিশ্চিত করুন')),
            ),
          ],
        ),
      ),
    ),
  );
}
