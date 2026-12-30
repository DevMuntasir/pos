import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:prescriptoo_pos/api.dart';
import 'package:prescriptoo_pos/models.dart';
import 'package:prescriptoo_pos/main.dart';
import 'package:prescriptoo_pos/store.dart';
import 'package:shared_preferences/shared_preferences.dart';

class DemoStore extends PosStore {
  @override
  Future<void> restore() async {
    startDemo();
  }
}

void main() {
  setUp(() {
    SharedPreferences.setMockInitialValues({});
    FlutterSecureStorage.setMockInitialValues({});
  });

  test(
    'interrupted checkout restores only to outbox and isolates users',
    () async {
      PosStore counter(String user) => PosStore()
        ..api = PosApi('https://pharmacy.example.com')
        ..session = {'user': user}
        ..profile = {'name': 'Counter 1'};
      final original = counter('cashier-a');
      original.cart.add(CartLine({'item_code': 'A', 'rate': 5, 'qty': 10}));
      original.checkoutId = 'stable-sale-request-0001';
      original.outbox.add({
        'request_id': original.checkoutId,
        'status': 'pending',
      });
      await original.persist();
      final restored = counter('cashier-a');
      restored.outbox.addAll(original.outbox);
      await restored.restoreCart();
      expect(restored.cart, isEmpty);
      expect(restored.outbox.single['request_id'], 'stable-sale-request-0001');
      final otherUser = counter('cashier-b');
      await otherUser.restoreCart();
      expect(otherUser.cart, isEmpty);
      expect(otherUser.outbox, isEmpty);
    },
  );

  test('cart preserves batch identity, stock bounds and discounts', () {
    final store = PosStore()..startDemo();
    final product = store.products.first;
    final batch = Map<String, dynamic>.from(product['batches'][0]);
    store.add(product, batch);
    store.add(product, batch);
    expect(store.cart.length, 1);
    expect(store.cart.single.qty, 2);
    store.update(store.cart.single, 10, 10);
    expect(store.subtotal, closeTo(10.8, .001));
    expect(() => store.update(store.cart.single, 1000, 0), throwsException);
    expect(
      () => store.update(store.cart.single, 1, double.nan),
      throwsException,
    );
  });

  test('held cart survives switching customers and resumes', () async {
    final store = PosStore()..startDemo();
    store.add(
      store.products.first,
      Map<String, dynamic>.from(store.products.first['batches'][0]),
    );
    await store.holdCart();
    expect(store.cart, isEmpty);
    await store.resume(store.held.first);
    expect(store.cart.single.code, 'NAPA');
    expect(store.held, isEmpty);
  });

  test(
    'auto FEFO skips expired batches and advances when a batch is exhausted',
    () {
      final store = PosStore()..startDemo();
      final product = Map<String, dynamic>.from(store.products.first);
      product['batches'] = [
        {
          'batch_no': 'expired',
          'expiry_date': '2000-01-01',
          'qty': 100,
          'rate': 1,
        },
        {
          'batch_no': 'later',
          'expiry_date': '2099-02-01',
          'qty': 10,
          'rate': 1,
        },
        {'batch_no': 'first', 'expiry_date': '2099-01-01', 'qty': 1, 'rate': 1},
      ];
      store.addAuto(product);
      store.addAuto(product);
      expect(store.cart.map((c) => c.batch!['batch_no']).toList(), [
        'first',
        'later',
      ]);
    },
  );

  test('checkout and hold wait for every barcode scan', () async {
    final store = PosStore()..startDemo();
    store.addAuto(store.products.first);
    store.pendingScans = 2;
    await expectLater(
      store.checkout([
        {'mode_of_payment': 'Cash', 'amount': 1.2},
      ]),
      throwsException,
    );
    await expectLater(store.holdCart(), throwsException);
    expect(store.sales, isEmpty);
    expect(store.cart.length, 1);
  });

  for (final size in [
    const Size(320, 740),
    const Size(390, 844),
    const Size(1440, 900),
  ]) {
    testWidgets('one-screen sale fits ${size.width} screen', (tester) async {
      tester.view.physicalSize = size;
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final store = DemoStore();
      await tester.pumpWidget(PosApp(store: store));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('fast-search')), findsOneWidget);
      expect(find.byKey(const Key('complete-sale')), findsOneWidget);
      await tester.tap(find.text('Napa 500 mg').first);
      await tester.pumpAndSettle();
      expect(store.cart.length, 1);
      expect(store.cart.single.batch!['batch_no'], 'BN-NAP-26');
      expect(find.text('View cart'), findsNothing);
      expect(find.text('Complete payment'), findsNothing);
      expect(tester.takeException(), isNull);
      await tester.tap(find.byKey(const Key('complete-sale')));
      await tester.pumpAndSettle();
      expect(store.cart, isEmpty);
      expect(store.sales.length, 1);
      expect(find.text('Sale complete'), findsNothing);
      expect(find.byKey(const Key('complete-sale')), findsOneWidget);
      expect(tester.takeException(), isNull);
      // The next customer starts immediately, without dismissing a receipt.
      await tester.tap(find.text('Napa 500 mg').first);
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const Key('complete-sale')));
      await tester.pumpAndSettle();
      expect(store.sales.length, 2);
      expect(tester.takeException(), isNull);
    });
  }

  testWidgets('fast lane keeps Rx verification mandatory', (tester) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final store = DemoStore();
    await tester.pumpWidget(PosApp(store: store));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Seclo 20 mg').first);
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('complete-sale')));
    await tester.pumpAndSettle();
    expect(store.sales, isEmpty);
    await tester.tap(find.text('Prescription verified by me'));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('complete-sale')));
    await tester.pumpAndSettle();
    expect(store.sales.length, 1);
    expect(tester.takeException(), isNull);
  });

  testWidgets('phone search and patient inputs fit with the keyboard open', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(tester.view.resetViewInsets);
    final store = DemoStore();
    await tester.pumpWidget(PosApp(store: store));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('fast-search')));
    tester.view.viewInsets = const FakeViewPadding(bottom: 300);
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
    await tester.tap(find.text('Napa 500 mg').first);
    await tester.pumpAndSettle();
    tester.view.viewInsets = const FakeViewPadding();
    await tester.pumpAndSettle();
    final details = find.text('Patient / doctor / prescription (optional)');
    await tester.ensureVisible(details);
    await tester.tap(details);
    await tester.pumpAndSettle();
    final patient = find.byWidgetPredicate(
      (w) => w is TextField && w.decoration?.labelText == 'Patient name',
    );
    await tester.ensureVisible(patient);
    await tester.tap(patient);
    tester.view.viewInsets = const FakeViewPadding(bottom: 300);
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
  });
}
