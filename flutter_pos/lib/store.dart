import 'dart:convert';
import 'dart:math';

import 'package:flutter/foundation.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'api.dart';
import 'models.dart';

class PosStore extends ChangeNotifier {
  void changed() => notifyListeners();
  final secure = const FlutterSecureStorage();
  PosApi? api;
  Json? session;
  Json? profile;
  List<Json> products = [];
  List<Json> sales = [];
  List<Json> outbox = [];
  List<Json> held = [];
  final List<CartLine> cart = [];
  String? customer;
  String customerLabel = '';
  bool submitting = false;
  int pendingScans = 0;
  void _editable() {
    if (submitting) throw Exception("Finishing the current sale. Please wait.");
  }

  bool demo = false;
  bool offline = false;
  bool busy = false;
  bool hasMore = false;
  bool bangla = false;
  String query = '';
  String? error;
  DateTime? lastSync;
  String? checkoutId;
  int _searchGeneration = 0;
  String tr(String en, String bn) => bangla ? bn : en;
  String get currency => '${profile?['currency'] ?? 'BDT'}';
  String get namespace =>
      '${api?.site}|${session?['user']}|${profile?['name']}';
  double get subtotal => cart.fold(0, (sum, line) => sum + line.total);
  double get count => cart.fold(0, (sum, line) => sum + line.qty);
  bool get pharmacist => session?['pharmacist'] == true;
  bool get hasShift => profile?['opening_entry'] != null;
  List<String> get paymentModes =>
      List<String>.from(profile?['payments'] ?? []);
  String get newId =>
      '${DateTime.now().microsecondsSinceEpoch}_${List.generate(12, (_) => Random.secure().nextInt(36).toRadixString(36)).join()}';

  Future<void> restore() async {
    try {
      final saved = await secure.read(key: 'pos_session');
      if (saved != null) {
        final data = Json.from(jsonDecode(saved));
        api = PosApi(data['site'], sid: data['sid'], csrf: data['csrf']);
        session = await api!.bootstrap();
        final profiles = List<Json>.from(
          (session!['profiles'] as List).map((p) => Json.from(p)),
        );
        if (profiles.isNotEmpty) {
          await selectProfile(profiles.first);
          await restoreCart();
        }
      }
    } catch (_) {
      session = null;
      api = null;
    }
    notifyListeners();
  }

  Future<void> login(String site, String user, String password) async {
    final uri = Uri.tryParse(site.trim());
    if (uri == null ||
        !['https', 'http'].contains(uri.scheme) ||
        uri.host.isEmpty ||
        uri.userInfo.isNotEmpty ||
        uri.hasQuery ||
        uri.hasFragment ||
        (uri.path.isNotEmpty && uri.path != '/')) {
      throw Exception(
        'Enter the pharmacy site URL, for example https://shop.example.com',
      );
    }
    final local =
        uri.host == 'localhost' ||
        uri.host.endsWith('.localhost') ||
        uri.host == '10.0.2.2' ||
        uri.host == '127.0.0.1';
    if (uri.scheme != 'https' && !local) {
      throw Exception('Use HTTPS for your pharmacy site.');
    }
    api = PosApi(site.trim().replaceFirst(RegExp(r'/$'), ''));
    session = await api!.login(user.trim(), password);
    demo = false;
    await secure.write(
      key: 'pos_session',
      value: jsonEncode({
        'site': api!.site,
        'sid': api!.sid,
        'csrf': api!.csrf,
      }),
    );
    final profiles = (session!['profiles'] as List)
        .map((p) => Json.from(p))
        .toList();
    if (profiles.isNotEmpty) await selectProfile(profiles.first);
    notifyListeners();
  }

  Future<void> selectProfile(Json value) async {
    _editable();
    if (cart.isNotEmpty) await holdCart();
    profile = value;
    customer = profile!['customer'];
    customerLabel = customer ?? '';
    cart.clear();
    products = [];
    query = '';
    checkoutId = null;
    outbox = _readList(await secure.read(key: 'outbox:$namespace'));
    held = _readList(await secure.read(key: 'held:$namespace'));
    await search('');
    notifyListeners();
  }

  List<Json> _readList(String? value) => value == null
      ? []
      : (jsonDecode(value) as List).map((p) => Json.from(p)).toList();

  Future<void> _writes = Future.value();
  Future<void> persist() {
    if (demo) return Future.value();
    final key = namespace;
    final pending = jsonEncode(outbox);
    final drafts = jsonEncode(held);
    final current = jsonEncode({
      'lines': cart.map((c) => c.toJson()).toList(),
      'customer': customer,
      'customer_label': customerLabel,
      'request_id': checkoutId,
    });
    _writes = _writes.catchError((Object _) {}).then((_) async {
      await secure.write(key: 'outbox:$key', value: pending);
      await secure.write(key: 'held:$key', value: drafts);
      await secure.write(key: 'cart:$key', value: current);
    });
    return _writes;
  }

  Future<void> restoreCart() async {
    if (demo) return;
    final saved = await secure.read(key: 'cart:$namespace');
    if (saved != null) {
      final data = Json.from(jsonDecode(saved));
      if (outbox.any((r) => r['request_id'] == data['request_id'])) {
        cart.clear();
        checkoutId = null;
        await persist();
        return;
      }
      cart.clear();
      cart.addAll(
        (data['lines'] as List).map((c) => CartLine.fromJson(Json.from(c))),
      );
      customer = data['customer'];
      customerLabel = data['customer_label'] ?? '';
      checkoutId = data['request_id'];
      notifyListeners();
    }
  }

  Future<void> search(String value, {bool more = false}) async {
    if (profile == null) return;
    query = value;
    final generation = ++_searchGeneration;
    if (demo) {
      notifyListeners();
      return;
    }
    busy = true;
    error = null;
    notifyListeners();
    try {
      final result = Json.from(
        await api!.call(
          'catalog',
          data: {
            'profile': profile!['name'],
            'search': value,
            'start': more ? products.length : 0,
          },
        ),
      );
      if (generation != _searchGeneration) return;
      final rows = (result['items'] as List).map((p) => Json.from(p)).toList();
      products = more ? [...products, ...rows] : rows;
      hasMore = result['has_more'] == true;
      offline = false;
      lastSync = DateTime.now();
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(
        'catalog:$namespace:$value',
        jsonEncode({'items': products, 'at': lastSync!.toIso8601String()}),
      );
    } on NetworkFailure {
      if (generation != _searchGeneration) return;
      offline = true;
      final prefs = await SharedPreferences.getInstance();
      final cache = prefs.getString('catalog:$namespace:$value');
      products = [];
      if (cache != null) {
        final data = Json.from(jsonDecode(cache));
        lastSync = DateTime.parse(data['at']);
        products = (data['items'] as List).map((p) => Json.from(p)).toList();
      }
      hasMore = false;
      error = products.isEmpty
          ? 'No cached products for this search. Reconnect to load them.'
          : null;
    } catch (e) {
      if (generation == _searchGeneration) error = cleanError(e);
    } finally {
      if (generation == _searchGeneration) {
        busy = false;
        notifyListeners();
      }
    }
  }

  void add(Json product, Json? batch) {
    _editable();
    if (product['medicine_category'] == 'unknown' ||
        product['has_serial_no'] == 1 ||
        (product['price_error'] != null && batch?['rate'] == null)) {
      throw Exception(
        'This medicine needs classification, pricing, or a serial-number workflow in ERPNext.',
      );
    }
    if (product['has_batch_no'] == 1 && batch == null) {
      throw Exception('Select a batch.');
    }
    if (batch != null && batch['rate'] == null) {
      throw Exception('Set the batch price in ERPNext.');
    }
    final candidate = CartLine(product, batch: batch);
    final index = cart.indexWhere((c) => c.key == candidate.key);
    if ((index < 0 ? 1 : cart[index].qty + 1) > candidate.available) {
      throw Exception('Not enough available stock.');
    }
    if (index < 0) {
      cart.add(candidate);
    } else {
      cart[index].qty++;
    }
    checkoutId = null;
    persist();
    notifyListeners();
  }

  void addAuto(Json product) {
    if (product['has_batch_no'] != 1) {
      add(product, null);
      return;
    }
    final today = DateTime.now();
    final date = DateTime(today.year, today.month, today.day);
    final batches =
        (product['batches'] as List).map((b) => Json.from(b)).where((b) {
          final expiry = DateTime.tryParse('${b['expiry_date']}');
          final used = cart
              .where(
                (c) =>
                    c.code == product['item_code'] &&
                    c.batch?['batch_no'] == b['batch_no'],
              )
              .fold<double>(0, (sum, c) => sum + c.qty);
          return b['rate'] != null &&
              amount(b['qty']) - used >= 1 &&
              (expiry == null || !expiry.isBefore(date));
        }).toList()..sort(
          (a, b) => '${a['expiry_date'] ?? '9999'}'.compareTo(
            '${b['expiry_date'] ?? '9999'}',
          ),
        );
    if (batches.isEmpty) {
      throw Exception('No priced, unexpired batch has enough stock.');
    }
    add(product, batches.first);
  }

  void update(CartLine line, double qty, double discount) {
    _editable();
    if (!qty.isFinite ||
        qty <= 0 ||
        qty > line.available ||
        !discount.isFinite ||
        discount < 0 ||
        discount > 100) {
      throw Exception(
        'Check quantity, available stock, and discount (0–100%).',
      );
    }
    line.qty = qty;
    line.discount = discount;
    checkoutId = null;
    persist();
    notifyListeners();
  }

  void remove(CartLine line) {
    _editable();
    cart.remove(line);
    checkoutId = null;
    persist();
    notifyListeners();
  }

  void replaceBatch(CartLine line, Json? batch, double qty, double discount) {
    _editable();
    if (batch?['batch_no'] == line.batch?['batch_no']) {
      update(line, qty, discount);
      return;
    }
    final replacement = CartLine(
      line.product,
      batch: batch,
      qty: qty,
      discount: discount,
    );
    if (cart.any((c) => c != line && c.key == replacement.key)) {
      throw Exception(
        'That batch is already in the order. Edit its existing line.',
      );
    }
    if (!qty.isFinite ||
        qty <= 0 ||
        qty > replacement.available ||
        !discount.isFinite ||
        discount < 0 ||
        discount > 100 ||
        (batch != null && batch['rate'] == null)) {
      throw Exception('Check batch stock, quantity, price and discount.');
    }
    final expiry = DateTime.tryParse('${batch?['expiry_date']}');
    final now = DateTime.now();
    if (expiry != null &&
        expiry.isBefore(DateTime(now.year, now.month, now.day))) {
      throw Exception('This batch has expired.');
    }
    cart[cart.indexOf(line)] = replacement;
    checkoutId = null;
    persist();
    notifyListeners();
  }

  Future<void> holdCart() async {
    _editable();
    if (pendingScans > 0) {
      throw Exception(
        'Wait for barcode scans to finish before holding this sale.',
      );
    }
    if (cart.isEmpty) return;
    held.add({
      'id': newId,
      'at': DateTime.now().toIso8601String(),
      'customer': customer,
      'customer_label': customerLabel,
      'items': cart.map((c) => c.toJson()).toList(),
    });
    cart.clear();
    customer = profile?['customer'];
    customerLabel = customer ?? '';
    checkoutId = null;
    await persist();
    notifyListeners();
  }

  Future<void> resume(Json draft) async {
    if (cart.isNotEmpty) await holdCart();
    cart.addAll(
      (draft['items'] as List).map((p) => CartLine.fromJson(Json.from(p))),
    );
    customer = draft['customer'];
    customerLabel = draft['customer_label'] ?? '';
    held.remove(draft);
    await persist();
    notifyListeners();
  }

  Future<Json> checkout(
    List<Json> payments, {
    bool verify = false,
    String patient = '',
    String doctor = '',
    double? expectedTotal,
  }) async {
    _editable();
    if (pendingScans > 0) {
      throw Exception(
        'Wait for barcode scans to finish before completing this sale.',
      );
    }
    submitting = true;
    notifyListeners();
    try {
      return await _checkout(
        payments,
        verify: verify,
        patient: patient,
        doctor: doctor,
        expectedTotal: expectedTotal,
      );
    } finally {
      submitting = false;
      notifyListeners();
    }
  }

  Future<Json> _checkout(
    List<Json> payments, {
    bool verify = false,
    String patient = '',
    String doctor = '',
    double? expectedTotal,
  }) async {
    if (cart.isEmpty || !hasShift) {
      throw Exception('Open a shift and add medicines first.');
    }
    checkoutId ??= newId;
    final payload = {
      'customer': customer,
      'expected_total': expectedTotal ?? subtotal,
      'items': cart.map((c) => c.toApi()).toList(),
      'payments': payments,
      'verify_prescription': verify,
      'patient': patient,
      'doctor': doctor,
    };
    final request = {
      'profile': profile!['name'],
      'payload': payload,
      'request_id': checkoutId,
    };
    if (demo) {
      final result = <String, dynamic>{
        'name': 'DEMO-${newId.split('_').last.substring(0, 6).toUpperCase()}',
        'customer_name': customerLabel,
        'currency': currency,
        'grand_total': subtotal,
        'outstanding_amount':
            subtotal -
            payments.fold<double>(0, (s, p) => s + amount(p['amount'])),
        'posting_date': DateTime.now().toIso8601String().substring(0, 10),
        'items': cart
            .map(
              (c) => {
                'item_name': c.product['item_name'],
                'qty': c.qty,
                'rate': c.rate,
                'amount': c.total,
                'batch_no': c.batch?['batch_no'],
              },
            )
            .toList(),
        'payments': payments,
      };
      sales.insert(0, result);
      cart.clear();
      checkoutId = null;
      notifyListeners();
      return result;
    }
    // Save the exact request before networking; a crash must retain its retry ID.
    final pending = <String, dynamic>{
      ...request,
      'at': DateTime.now().toIso8601String(),
      'status': 'pending',
      'error': '',
    };
    if (!outbox.any((r) => r['request_id'] == checkoutId)) outbox.add(pending);
    await persist();
    try {
      final result = Json.from(
        await api!.call('checkout', data: request, post: true),
      );
      outbox.removeWhere((r) => r['request_id'] == checkoutId);
      cart.clear();
      checkoutId = null;
      offline = false;
      await persist();
      notifyListeners();
      return result;
    } on NetworkFailure {
      offline = true;
      pending['status'] = 'pending';
      cart.clear();
      checkoutId = null;
      await persist();
      notifyListeners();
      return {'queued': true, 'name': request['request_id']};
    } catch (e) {
      outbox.removeWhere((r) => r['request_id'] == checkoutId);
      await persist();
      notifyListeners();
      rethrow;
    }
  }

  Future<void> sync() async {
    if (demo) return;
    for (final entry in List<Json>.from(outbox)) {
      if (entry['status'] == 'review') continue;
      try {
        await api!.call(
          'checkout',
          data: {
            'profile': entry['profile'],
            'payload': entry['payload'],
            'request_id': entry['request_id'],
          },
          post: true,
        );
        outbox.remove(entry);
      } on NetworkFailure {
        offline = true;
        break;
      } catch (e) {
        entry['status'] = 'review';
        entry['error'] = cleanError(e);
      }
      await persist();
    }
    notifyListeners();
  }

  Future<void> loadSales() async {
    if (demo) return;
    sales = (await api!.call(
      'invoices',
      data: {'profile': profile!['name']},
    ) as List).map((p) => Json.from(p)).toList();
    notifyListeners();
  }

  Future<void> openShift(Json balances) async {
    profile!['opening_entry'] = demo
        ? 'DEMO-SHIFT'
        : await api!.call(
            'open_shift',
            data: {'profile': profile!['name'], 'balances': balances},
            post: true,
          );
    notifyListeners();
  }

  Future<void> logout() async {
    _editable();
    await persist();
    if (!demo) {
      try {
        await api?.dio.post('/api/method/logout');
      } catch (_) {}
      await secure.delete(key: 'pos_session');
    }
    session = null;
    profile = null;
    api = null;
    products = [];
    sales = [];
    cart.clear();
    outbox = [];
    held = [];
    demo = false;
    offline = false;
    error = null;
    notifyListeners();
  }

  void startDemo() {
    demo = true;
    session = {
      'user': 'demo',
      'full_name': 'Ayesha Rahman',
      'pharmacist': true,
    };
    profile = {
      'name': 'Main counter',
      'company': 'Prescriptoo Pharmacy',
      'currency': 'BDT',
      'customer': 'Walk-in Customer',
      'payments': ['Cash', 'bKash', 'Nagad', 'Card'],
      'allow_partial_payment': 1,
      'allow_discount_change': 1,
      'opening_entry': 'DEMO-SHIFT',
    };
    customer = 'Walk-in Customer';
    customerLabel = customer!;
    lastSync = DateTime.now();
    products = [
      _sample(
        'Napa',
        'Paracetamol',
        '500 mg',
        'Tablet & Capsule',
        1.2,
        480,
        'otc',
      ),
      _sample(
        'Seclo',
        'Omeprazole',
        '20 mg',
        'Tablet & Capsule',
        6,
        220,
        'prescription',
      ),
      _sample(
        'Fexo',
        'Fexofenadine',
        '120 mg',
        'Tablet & Capsule',
        9,
        180,
        'prescription',
      ),
      _sample(
        'ORS Saline',
        'Oral rehydration salts',
        '10.25 g',
        'Other Medicine',
        7,
        90,
        'otc',
      ),
      _sample(
        'Ace',
        'Paracetamol',
        '500 mg',
        'Tablet & Capsule',
        1.2,
        360,
        'otc',
      ),
      _sample(
        'Savlon',
        'Chlorhexidine + Cetrimide',
        '100 ml',
        'Topical',
        60,
        34,
        'otc',
      ),
      _sample(
        'Ceevit',
        'Vitamin C',
        '250 mg',
        'Tablet & Capsule',
        2,
        150,
        'otc',
      ),
      _sample(
        'Moxacil',
        'Amoxicillin',
        '500 mg',
        'Tablet & Capsule',
        7,
        60,
        'antibiotic',
      ),
    ];
    notifyListeners();
  }

  Json _sample(
    String name,
    String generic,
    String strength,
    String group,
    double rate,
    int qty,
    String category,
  ) => {
    'item_code': name.toUpperCase().replaceAll(' ', '-'),
    'item_name': name,
    'generic_name': generic,
    'strength': strength,
    'item_group': group,
    'rate': rate,
    'qty': qty,
    'stock_uom': 'Pcs',
    'medicine_category': category,
    'has_batch_no': 1,
    'batches': [
      {
        'batch_no': 'BN-${name.substring(0, 3).toUpperCase()}-26',
        'expiry_date': '2028-06-30',
        'qty': qty,
        'mrp': rate,
        'rate': rate,
      },
    ],
  };
}

String cleanError(Object error) =>
    error.toString().replaceFirst('Exception: ', '');
