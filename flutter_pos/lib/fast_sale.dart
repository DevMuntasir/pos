import 'dart:async';
import 'dart:convert';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'api.dart';
import 'checkout.dart';
import 'main.dart';
import 'models.dart';
import 'operations.dart';
import 'store.dart';
import 'widgets.dart';

/// A counter stays on this screen from the first scan to the next customer.
class FastSaleView extends StatefulWidget {
  const FastSaleView({super.key, required this.store});
  final PosStore store;
  @override
  State<FastSaleView> createState() => _FastSaleViewState();
}

class _FastSaleViewState extends State<FastSaleView> {
  final search = TextEditingController();
  final searchFocus = FocusNode();
  final cartKey = GlobalKey<FastCartState>();
  Timer? debounce;
  bool inStock = true;
  PosStore get s => widget.store;
  @override
  void dispose() {
    search.dispose();
    searchFocus.dispose();
    debounce?.cancel();
    super.dispose();
  }

  void add(Json product) {
    try {
      s.addAuto(product);
      if (MediaQuery.viewInsetsOf(context).bottom > 0) searchFocus.unfocus();
    } catch (e) {
      toast(context, e);
    }
  }

  Future<void> _scanTail = Future.value();
  Future<void> scan(String code) {
    debounce?.cancel();
    final value = code.trim();
    if (value.isEmpty || s.submitting) return Future.value();
    s.pendingScans++;
    s.changed();
    _scanTail = _scanTail.catchError((Object _) {}).then((_) async {
      try {
        if (!mounted) return;
        Json product;
        if (s.demo) {
          final matches = s.products
              .where(
                (p) =>
                    '${p['item_code']}'.toLowerCase() == value.toLowerCase() ||
                    '${p['item_name']}'.toLowerCase() == value.toLowerCase(),
              )
              .toList();
          if (matches.length != 1) {
            throw Exception(
              'Scan an exact barcode or item code, or tap a search result.',
            );
          }
          product = matches.single;
        } else {
          product = Json.from(
            await s.api!.call(
              'scan_item',
              data: {'profile': s.profile!['name'], 'barcode': value},
            ),
          );
        }
        if (!mounted) return;
        add(product);
        if (search.text.trim() == value) {
          search.clear();
          if (s.query.isNotEmpty) s.search('');
        }
        searchFocus.requestFocus();
      } catch (e) {
        if (mounted) toast(context, e);
      } finally {
        s.pendingScans--;
        s.changed();
      }
    });
    return _scanTail;
  }

  @override
  Widget build(BuildContext context) => CallbackShortcuts(
    bindings: {
      const SingleActivator(LogicalKeyboardKey.f2): searchFocus.requestFocus,
      const SingleActivator(LogicalKeyboardKey.f4): () =>
          cartKey.currentState?.complete(),
      const SingleActivator(LogicalKeyboardKey.f8): () {
        if (!s.submitting && s.pendingScans == 0) {
          s.holdCart();
        }
      },
    },
    child: LayoutBuilder(
      builder: (context, box) {
        final wide = box.maxWidth >= 750;
        final keyboard = MediaQuery.viewInsetsOf(context).bottom > 0;
        final searchInput = !wide && keyboard && searchFocus.hasFocus;
        final detailsInput = !wide && keyboard && !searchFocus.hasFocus;
        final rxOrder = s.cart.any(
          (c) => c.product['medicine_category'] != 'otc',
        );
        final catalog = Column(
          children: [
            Padding(
              padding: EdgeInsets.fromLTRB(12, wide ? 18 : 10, 12, 8),
              child: TextField(
                key: const Key('fast-search'),
                controller: search,
                focusNode: searchFocus,
                autofocus: wide,
                onChanged: (v) {
                  setState(() {});
                  debounce?.cancel();
                  debounce = Timer(
                    const Duration(milliseconds: 200),
                    () => s.search(v),
                  );
                },
                onSubmitted: scan,
                decoration: InputDecoration(
                  hintText: s.tr(
                    'Scan barcode or search medicine · F2',
                    'বারকোড স্ক্যান বা ওষুধ খুঁজুন',
                  ),
                  prefixIcon: const Icon(Icons.qr_code_scanner, color: teal),
                  suffixIcon: search.text.isEmpty
                      ? const Icon(Icons.search, color: muted)
                      : IconButton(
                          tooltip: 'Clear search',
                          onPressed: () {
                            search.clear();
                            s.search('');
                            searchFocus.requestFocus();
                          },
                          icon: const Icon(Icons.close),
                        ),
                  isDense: true,
                  contentPadding: const EdgeInsets.symmetric(
                    horizontal: 12,
                    vertical: 14,
                  ),
                ),
              ),
            ),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 12),
              child: Row(
                children: [
                  Text(
                    s.tr('MEDICINES', 'ওষুধ'),
                    style: const TextStyle(
                      color: muted,
                      fontSize: 10,
                      letterSpacing: 1,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  const Spacer(),
                  SizedBox(
                    height: 32,
                    child: Row(
                      children: [
                        Checkbox(
                          value: inStock,
                          visualDensity: VisualDensity.compact,
                          onChanged: (v) => setState(() => inStock = v!),
                        ),
                        const Text(
                          'In stock',
                          style: TextStyle(fontSize: 11, color: muted),
                        ),
                      ],
                    ),
                  ),
                  IconButton(
                    tooltip: 'Refresh medicines',
                    visualDensity: VisualDensity.compact,
                    onPressed: () => s.search(search.text),
                    icon: const Icon(Icons.refresh, size: 18, color: muted),
                  ),
                ],
              ),
            ),
            if (s.busy) const LinearProgressIndicator(minHeight: 2),
            Expanded(child: catalogRows(wide)),
          ],
        );
        final cart = FastCart(
          key: cartKey,
          store: s,
          compact: !wide,
          inputMode: searchInput,
          nextCustomer: () {
            search.clear();
            searchFocus.requestFocus();
          },
        );
        return wide
            ? Row(
                children: [
                  Expanded(child: catalog),
                  SizedBox(
                    width: math.min(430, box.maxWidth * .46),
                    child: cart,
                  ),
                ],
              )
            : Column(
                children: [
                  if (!detailsInput) Expanded(child: catalog),
                  SizedBox(
                    height: detailsInput
                        ? box.maxHeight
                        : searchInput
                        ? 62
                        : math.min(
                            rxOrder ? 450 : 370,
                            box.maxHeight * (rxOrder ? .68 : .57),
                          ),
                    child: cart,
                  ),
                ],
              );
      },
    ),
  );
  Widget catalogRows(bool wide) {
    final items = s.products
        .where(
          (p) =>
              (!inStock || amount(p['qty']) > 0) &&
              (!(s.demo || s.busy || search.text.trim() != s.query) ||
                  '${p['item_name']} ${p['item_code']} ${p['generic_name']}'
                      .toLowerCase()
                      .contains(search.text.toLowerCase())),
        )
        .toList();
    if (items.isEmpty) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Text(
            s.error ?? (s.busy ? 'Loading…' : 'No medicines found'),
            style: const TextStyle(color: muted),
          ),
        ),
      );
    }
    return ListView.builder(
      padding: const EdgeInsets.symmetric(horizontal: 12),
      itemCount: items.length + (s.hasMore ? 1 : 0),
      itemBuilder: (context, i) {
        if (i == items.length) {
          return TextButton(
            onPressed: () => s.search(search.text, more: true),
            child: const Text('Load more'),
          );
        }
        final p = items[i];
        final rx = p['medicine_category'] != 'otc';
        return Padding(
          padding: const EdgeInsets.only(bottom: 5),
          child: Material(
            color: Colors.white,
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(10),
              side: const BorderSide(color: border),
            ),
            child: InkWell(
              onTap: amount(p['qty']) > 0 && !s.submitting
                  ? () => add(p)
                  : null,
              borderRadius: BorderRadius.circular(10),
              child: Padding(
                padding: EdgeInsets.symmetric(
                  horizontal: 12,
                  vertical: wide ? 12 : 8,
                ),
                child: Row(
                  children: [
                    if (wide) ...[
                      const Icon(
                        Icons.medication_outlined,
                        color: teal,
                        size: 22,
                      ),
                      const SizedBox(width: 12),
                    ],
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Flexible(
                                child: Text(
                                  '${p['item_name']} ${p['strength'] ?? ''}',
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: const TextStyle(
                                    fontWeight: FontWeight.w700,
                                    fontSize: 14,
                                  ),
                                ),
                              ),
                              if (rx) ...[
                                const SizedBox(width: 5),
                                const Pill(
                                  label: 'Rx',
                                  color: Color(0xFF99723B),
                                ),
                              ],
                            ],
                          ),
                          const SizedBox(height: 3),
                          Text(
                            '${p['generic_name'] ?? ''} · ${p['qty']} ${p['stock_uom']}',
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(color: muted, fontSize: 10),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(width: 8),
                    Text(
                      money(amount(p['rate'])),
                      style: const TextStyle(
                        fontWeight: FontWeight.w800,
                        fontSize: 14,
                      ),
                    ),
                    const SizedBox(width: 12),
                    const Icon(Icons.add_circle, color: teal, size: 26),
                  ],
                ),
              ),
            ),
          ),
        );
      },
    );
  }
}

class FastCart extends StatefulWidget {
  const FastCart({
    super.key,
    required this.store,
    required this.compact,
    required this.nextCustomer,
    this.inputMode = false,
  });
  final PosStore store;
  final bool compact;
  final bool inputMode;
  final VoidCallback nextCustomer;
  @override
  State<FastCart> createState() => FastCartState();
}

class FastCartState extends State<FastCart> {
  final received = TextEditingController();
  final patient = TextEditingController();
  final doctor = TextEditingController();
  bool verified = false, working = false, quoting = false;
  String mode = 'Cash', signature = '';
  double? quotedTotal;
  String? quoteError, notice, lastNotice;
  Json? lastReceipt;
  Timer? quoteTimer;
  int generation = 0;
  PosStore get s => widget.store;
  bool get needsRx =>
      s.cart.any((c) => c.product['medicine_category'] != 'otc');
  double get total => quotedTotal ?? s.subtotal;
  @override
  void initState() {
    super.initState();
    s.addListener(scheduleQuote);
    scheduleQuote();
  }

  @override
  void dispose() {
    s.removeListener(scheduleQuote);
    quoteTimer?.cancel();
    received.dispose();
    patient.dispose();
    doctor.dispose();
    super.dispose();
  }

  void scheduleQuote({bool force = false}) {
    final next = jsonEncode({
      'profile': s.profile?['name'],
      'customer': s.customer,
      'items': s.cart.map((c) => c.toApi()).toList(),
    });
    if (!force && next == signature) {
      return;
    }
    signature = next;
    generation++;
    quoteTimer?.cancel();
    if (s.paymentModes.isNotEmpty && !s.paymentModes.contains(mode)) {
      mode = s.paymentModes.first;
    }
    if (s.cart.isEmpty) {
      quotedTotal = null;
      quoteError = null;
      quoting = false;
      verified = false;
      received.clear();
      patient.clear();
      doctor.clear();
      if (mounted) {
        setState(() {});
      }
      return;
    }
    lastNotice = null;
    lastReceipt = null;
    notice = null;
    if (s.demo) {
      quotedTotal = s.subtotal;
      quoting = false;
      if (mounted) {
        setState(() {});
      }
      return;
    }
    quotedTotal = null;
    quoteError = null;
    quoting = true;
    if (mounted) {
      setState(() {});
    }
    final current = generation;
    quoteTimer = Timer(const Duration(milliseconds: 180), () async {
      try {
        final result = Json.from(
          await s.api!.call(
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
          ),
        );
        if (mounted && current == generation) {
          setState(() {
            quotedTotal = amount(result['grand_total']);
            quoting = false;
          });
        }
      } on NetworkFailure {
        if (mounted && current == generation) {
          setState(() {
            quoting = false;
            quoteError = 'Offline: request will need ERPNext acceptance.';
          });
        }
      } catch (e) {
        if (mounted && current == generation) {
          setState(() {
            quoting = false;
            quoteError = cleanError(e);
          });
        }
      }
    });
  }

  Future<void> complete() async {
    if (working || quoting || s.cart.isEmpty) return;
    if (s.pendingScans > 0) {
      _warn("Finishing barcode scans. Please wait.");
      return;
    }
    if (!s.hasShift) {
      await shiftDialog(context, s);
      scheduleQuote(force: true);
      return;
    }
    if (needsRx && (!verified || !s.pharmacist)) {
      _warn('A pharmacist must verify the prescription checkbox.');
      return;
    }
    if (s.cart.any((c) => c.product['medicine_category'] == 'controlled') &&
        (patient.text.trim().isEmpty || doctor.text.trim().isEmpty)) {
      _warn('Enter patient and doctor in Prescription details.');
      return;
    }
    if (received.text.isNotEmpty &&
        (double.tryParse(received.text) == null ||
            !amount(received.text).isFinite ||
            amount(received.text) < 0)) {
      _warn('Enter a valid received amount.');
      return;
    }
    if (mode == 'Cash' &&
        received.text.isNotEmpty &&
        amount(received.text) + .01 < total) {
      _warn(
        'Received cash is below total. Use Split / due for a partial payment.',
      );
      return;
    }
    if (!s.demo &&
        quotedTotal == null &&
        quoteError != 'Offline: request will need ERPNext acceptance.') {
      _warn(quoteError ?? 'Wait for the confirmed total.');
      return;
    }
    setState(() => working = true);
    try {
      final selectedMode = s.paymentModes.contains(mode)
          ? mode
          : s.paymentModes.first;
      final change = mode == 'Cash' && received.text.isNotEmpty
          ? (amount(received.text) - total).clamp(0, double.infinity)
          : 0;
      final result = await s.checkout(
        [
          {'mode_of_payment': selectedMode, 'amount': total},
        ],
        verify: verified,
        patient: patient.text,
        doctor: doctor.text,
        expectedTotal: total,
      );
      if (!mounted) return;
      received.clear();
      patient.clear();
      doctor.clear();
      verified = false;
      s.customer = s.profile?['customer'];
      s.customerLabel = s.customer ?? '';
      await s.persist();
      s.changed();
      if (!mounted) return;
      showResult(result, change: change);
    } catch (e) {
      if (mounted) {
        _warn(e);
        scheduleQuote(force: true);
      }
    } finally {
      if (mounted) setState(() => working = false);
    }
  }

  void _warn(Object value) {
    if (mounted) setState(() => notice = cleanError(value));
  }

  void showResult(Json result, {num change = 0}) {
    if (!mounted) return;
    setState(() {
      notice = null;
      lastReceipt = result['queued'] == true ? null : result;
      lastNotice = result['queued'] == true
          ? 'Pending request - wait for ERPNext acceptance.'
          : 'Saved - ${result['name']}${change > 0 ? ' - Change ${money(change)}' : ''}';
    });
    widget.nextCustomer();
  }

  @override
  Widget build(BuildContext context) => widget.inputMode
      ? Material(
          color: Colors.white,
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
            child: Row(
              children: [
                Expanded(
                  child: Text(
                    '${s.cart.length} items · ${s.currency} ${money(total)}',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontWeight: FontWeight.w700),
                  ),
                ),
                const SizedBox(width: 8),
                FilledButton(
                  onPressed:
                      working || quoting || s.pendingScans > 0 || s.cart.isEmpty
                      ? null
                      : complete,
                  child: const Text('Complete'),
                ),
              ],
            ),
          ),
        )
      : Material(
          color: Colors.white,
          child: Column(
            children: [
              Container(
                decoration: const BoxDecoration(
                  border: Border(
                    top: BorderSide(color: border),
                    bottom: BorderSide(color: border),
                  ),
                ),
                padding: const EdgeInsets.only(left: 12, right: 4),
                child: Row(
                  children: [
                    Text(
                      '${s.tr('Order', 'অর্ডার')} · ${s.cart.length}',
                      style: const TextStyle(
                        fontWeight: FontWeight.w800,
                        fontSize: 14,
                      ),
                    ),
                    const SizedBox(width: 6),
                    Expanded(
                      child: TextButton.icon(
                        onPressed: working
                            ? null
                            : () => showModalBottomSheet(
                                context: context,
                                isScrollControlled: true,
                                showDragHandle: true,
                                useSafeArea: true,
                                builder: (_) => CustomerSheet(store: s),
                              ),
                        icon: const Icon(Icons.person_outline, size: 16),
                        label: Text(
                          s.customerLabel.isEmpty ? 'Walk-in' : s.customerLabel,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(fontSize: 11),
                        ),
                      ),
                    ),
                    IconButton(
                      tooltip: 'Hold sale · F8',
                      visualDensity: VisualDensity.compact,
                      onPressed: working || s.pendingScans > 0 || s.cart.isEmpty
                          ? null
                          : () async {
                              await s.holdCart();
                              received.clear();
                              patient.clear();
                              doctor.clear();
                              verified = false;
                              widget.nextCustomer();
                            },
                      icon: const Icon(Icons.pause_circle_outline, size: 21),
                    ),
                  ],
                ),
              ),
              if (lastNotice != null)
                Container(
                  color: const Color(0xFFE8F4F0),
                  padding: const EdgeInsets.only(left: 12, right: 4),
                  child: Row(
                    children: [
                      Expanded(
                        child: Text(
                          lastNotice!,
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(fontSize: 11, color: teal),
                        ),
                      ),
                      if (lastReceipt != null)
                        TextButton(
                          onPressed: () =>
                              showReceipt(context, s, lastReceipt!),
                          child: const Text(
                            'Receipt',
                            style: TextStyle(fontSize: 11),
                          ),
                        ),
                    ],
                  ),
                ),
              Expanded(
                child: s.cart.isEmpty
                    ? const Center(
                        child: Text(
                          'Tap or scan medicines to add to this order',
                          style: TextStyle(color: muted, fontSize: 12),
                        ),
                      )
                    : ListView(
                        children: [
                          for (final line in s.cart) orderLine(line),
                          ExpansionTile(
                            key: ValueKey('rx-${s.cart.isEmpty}'),
                            dense: true,
                            visualDensity: VisualDensity.compact,
                            tilePadding: const EdgeInsets.symmetric(
                              horizontal: 12,
                            ),
                            title: Text(
                              'Patient / doctor / prescription${needsRx ? ' · Rx' : ' (optional)'}',
                              style: const TextStyle(fontSize: 11, color: teal),
                            ),
                            childrenPadding: const EdgeInsets.symmetric(
                              horizontal: 12,
                              vertical: 8,
                            ),
                            children: [
                              TextField(
                                controller: patient,
                                decoration: const InputDecoration(
                                  labelText: 'Patient name',
                                  isDense: true,
                                ),
                              ),
                              const SizedBox(height: 8),
                              TextField(
                                controller: doctor,
                                decoration: const InputDecoration(
                                  labelText: 'Doctor name',
                                  isDense: true,
                                ),
                              ),
                              if (!needsRx)
                                CheckboxListTile(
                                  contentPadding: EdgeInsets.zero,
                                  dense: true,
                                  value: verified,
                                  onChanged: s.pharmacist
                                      ? (v) => setState(() => verified = v!)
                                      : null,
                                  title: const Text(
                                    'Prescription verified',
                                    style: TextStyle(fontSize: 12),
                                  ),
                                ),
                            ],
                          ),
                        ],
                      ),
              ),
              if (needsRx)
                CheckboxListTile(
                  contentPadding: const EdgeInsets.symmetric(horizontal: 12),
                  dense: true,
                  visualDensity: VisualDensity.compact,
                  value: verified,
                  onChanged: s.pharmacist
                      ? (v) => setState(() => verified = v!)
                      : null,
                  title: Text(
                    s.pharmacist
                        ? 'Prescription verified by me'
                        : 'Pharmacist sign-in required',
                    style: const TextStyle(fontSize: 12),
                  ),
                  controlAffinity: ListTileControlAffinity.leading,
                ),
              Container(
                padding: const EdgeInsets.fromLTRB(12, 6, 12, 10),
                decoration: const BoxDecoration(
                  border: Border(top: BorderSide(color: border)),
                ),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    SizedBox(
                      height: 32,
                      child: Row(
                        children: [
                          Expanded(
                            child: ListView(
                              scrollDirection: Axis.horizontal,
                              children: [
                                for (final payment in s.paymentModes)
                                  Padding(
                                    padding: const EdgeInsets.only(right: 6),
                                    child: ChoiceChip(
                                      label: Text(
                                        payment,
                                        style: const TextStyle(fontSize: 11),
                                      ),
                                      selected: mode == payment,
                                      showCheckmark: false,
                                      visualDensity: VisualDensity.compact,
                                      padding: EdgeInsets.zero,
                                      onSelected: working
                                          ? null
                                          : (_) =>
                                                setState(() => mode = payment),
                                    ),
                                  ),
                              ],
                            ),
                          ),
                          TextButton(
                            onPressed:
                                working || s.pendingScans > 0 || s.cart.isEmpty
                                ? null
                                : () => showModalBottomSheet(
                                    context: context,
                                    isScrollControlled: true,
                                    useSafeArea: true,
                                    showDragHandle: true,
                                    builder: (_) => CheckoutSheet(
                                      store: s,
                                      fastResult: true,
                                      initialPatient: patient.text,
                                      initialDoctor: doctor.text,
                                      initialVerified: verified,
                                      onCompleted: showResult,
                                    ),
                                  ),
                            child: const Text(
                              'Split / due',
                              style: TextStyle(fontSize: 11),
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 8),
                    Row(
                      children: [
                        if (mode == 'Cash')
                          SizedBox(
                            width: widget.compact ? 124 : 155,
                            child: TextField(
                              key: const Key('cash-received'),
                              controller: received,
                              keyboardType:
                                  const TextInputType.numberWithOptions(
                                    decimal: true,
                                  ),
                              onChanged: (_) => setState(() {}),
                              decoration: const InputDecoration(
                                hintText: 'Received (optional)',
                                isDense: true,
                                contentPadding: EdgeInsets.symmetric(
                                  horizontal: 9,
                                  vertical: 10,
                                ),
                              ),
                            ),
                          )
                        else
                          const Icon(
                            Icons.account_balance_wallet_outlined,
                            color: teal,
                            size: 22,
                          ),
                        const Spacer(),
                        Column(
                          crossAxisAlignment: CrossAxisAlignment.end,
                          children: [
                            Text(
                              quoting
                                  ? 'Updating total…'
                                  : quotedTotal != null || s.demo
                                  ? 'Total'
                                  : 'Estimate',
                              style: const TextStyle(
                                fontSize: 10,
                                color: muted,
                              ),
                            ),
                            Text(
                              '${s.currency} ${money(total)}',
                              style: const TextStyle(
                                fontSize: 19,
                                fontWeight: FontWeight.w800,
                              ),
                            ),
                            if (mode == 'Cash' && received.text.isNotEmpty)
                              Text(
                                'Change ${money((amount(received.text) - total).clamp(0, double.infinity))}',
                                style: const TextStyle(
                                  fontSize: 10,
                                  color: teal,
                                ),
                              ),
                          ],
                        ),
                      ],
                    ),
                    if (notice != null)
                      Padding(
                        padding: const EdgeInsets.only(top: 4),
                        child: Text(
                          notice!,
                          maxLines: 2,
                          style: const TextStyle(
                            fontSize: 11,
                            color: Colors.red,
                          ),
                        ),
                      ),
                    if (quoteError != null && !quoting)
                      Padding(
                        padding: const EdgeInsets.only(top: 4),
                        child: Text(
                          quoteError!,
                          maxLines: 2,
                          style: const TextStyle(
                            fontSize: 10,
                            color: Colors.orange,
                          ),
                        ),
                      ),
                    const SizedBox(height: 8),
                    SizedBox(
                      width: double.infinity,
                      child: FilledButton(
                        key: const Key('complete-sale'),
                        style: FilledButton.styleFrom(
                          minimumSize: const Size(48, 45),
                        ),
                        onPressed:
                            working ||
                                quoting ||
                                s.pendingScans > 0 ||
                                s.cart.isEmpty ||
                                s.paymentModes.isEmpty
                            ? null
                            : complete,
                        child: working
                            ? const SizedBox(
                                width: 18,
                                height: 18,
                                child: CircularProgressIndicator(
                                  strokeWidth: 2,
                                ),
                              )
                            : Text(
                                s.pendingScans > 0
                                    ? 'Scanning ${s.pendingScans}…'
                                    : !s.hasShift
                                    ? 'Open shift'
                                    : s.tr(
                                        'Complete sale · F4',
                                        'বিক্রি সম্পন্ন করুন · F4',
                                      ),
                              ),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        );
  Widget orderLine(CartLine line) => Container(
    decoration: const BoxDecoration(
      border: Border(bottom: BorderSide(color: border)),
    ),
    padding: const EdgeInsets.only(left: 12, right: 4),
    child: Row(
      children: [
        Expanded(
          child: InkWell(
            onTap: working ? null : () => editLine(context, s, line),
            child: Padding(
              padding: const EdgeInsets.symmetric(vertical: 9),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    '${line.product['item_name']} ${line.product['strength'] ?? ''}',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      fontWeight: FontWeight.w700,
                      fontSize: 12,
                    ),
                  ),
                  const SizedBox(height: 3),
                  Text(
                    '${line.batch?['batch_no'] ?? line.product['stock_uom']} · ${money(line.rate)}${line.discount > 0 ? ' · -${line.discount}%' : ''}',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(color: muted, fontSize: 9),
                  ),
                ],
              ),
            ),
          ),
        ),
        IconButton(
          tooltip: 'Decrease quantity',
          visualDensity: VisualDensity.compact,
          onPressed: working
              ? null
              : () {
                  if (line.qty <= 1) {
                    s.remove(line);
                  } else {
                    s.update(line, line.qty - 1, line.discount);
                  }
                },
          icon: const Icon(Icons.remove, size: 17),
        ),
        Text(
          '${line.qty % 1 == 0 ? line.qty.toInt() : line.qty}',
          style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700),
        ),
        IconButton(
          tooltip: 'Increase quantity',
          visualDensity: VisualDensity.compact,
          onPressed: working
              ? null
              : () {
                  try {
                    s.update(line, line.qty + 1, line.discount);
                  } catch (e) {
                    _warn(e);
                  }
                },
          icon: const Icon(Icons.add, size: 17),
        ),
        SizedBox(
          width: 48,
          child: Text(
            money(line.total),
            textAlign: TextAlign.end,
            style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w800),
          ),
        ),
        IconButton(
          tooltip: 'Remove line',
          visualDensity: VisualDensity.compact,
          onPressed: working ? null : () => s.remove(line),
          icon: const Icon(Icons.close, size: 15, color: muted),
        ),
      ],
    ),
  );
}
