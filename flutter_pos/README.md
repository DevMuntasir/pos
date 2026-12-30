# Prescriptoo Flutter POS

Material 3 Flutter counter connected to the existing `pharmacy_bd` Frappe app. Android, Windows and web scaffolding is included. No administrator API key is embedded in the app.

## Start

1. Install/migrate the backend on each pharmacy site:

   ```sh
   bench --site pharmacy-a.localhost migrate
   bench --site pharmacy-a.localhost clear-cache
   ```

2. Start the existing ERPNext trial using the root `run-project.ps1`.
3. In this directory run:

   ```sh
   flutter pub get
   flutter run -d windows
   # Android device / emulator:
   flutter run --dart-define=PHARMACY_URL=https://your-pharmacy.example.com
   ```

4. Sign in with the pharmacy site's own ERPNext user. The user needs an assigned POS Profile and normal Item, Batch, Item Price, Customer, invoice and opening/closing permissions. Pharmacists need the `Pharmacist` role.

Use **Explore the demo** for sample data without a backend. Demo invoices never reach ERPNext.

## Browser preview on the existing site

Run `powershell -ExecutionPolicy Bypass -File .\build-preview.ps1`, then open `http://pharmacy-a.localhost:8000/mobile`. The build is copied to `pharmacy_bd/public/mobile`, served through Frappe's asset link. If assets are not linked yet, run `bench build --app pharmacy_bd` in the bench.

Host web builds on the **same origin** as the pharmacy backend. Browser sessions use HttpOnly cookies and the server's CSRF token. Cross-origin development requires an explicit credentialed CORS setup; do not enable wildcard CORS or disable CSRF.

The existing trial port is bound to Windows loopback. A physical phone needs a reachable HTTPS site; `pharmacy-a.localhost` on the phone refers to the phone itself. Use a development reverse proxy with the correct tenant hostname. Android release builds require HTTPS. Only the app's URL validation permits HTTP loopback for local development; Android networking policy still applies.

## Implemented

### Fast counter flow

Normal sale: **tap/scan medicine → adjust quantity if needed → Complete sale**. Catalog, order, payment selection, received cash/change and completion stay on one screen on phones and desktops. No batch, cart, payment or receipt dialog is required for an ordinary sale.

- Tap adds from the earliest-expiring priced batch with remaining stock. Repeated taps increase quantity; the next available batch is used when the first is exhausted. Tap an order line for quantity, discount or an explicit batch override.
- Search supports keyboard-wedge scanners. Enter submits an exact barcode/item code. Scan requests are queued in order, and checkout/hold waits for all scans to finish.
- **F2** focuses search, **F4** completes the sale, **F8** holds the order.
- Cash is the default; choose bKash/Nagad/Card inline. **Split / due** opens the optional detailed payment form.
- Patient/doctor details live in a collapsed optional section. Rx verification remains mandatory for restricted medicines; controlled medicines still require patient/doctor details.
- Pricing/tax totals load in the background. The cashier sees the confirmed total before completing a connected sale.
- Completion shows an inline saved/change message and an optional **Receipt** action. It immediately resets to the next walk-in customer, without a mandatory receipt popup.
- Phone layout adapts while the search or patient-details keyboard is open.

- Responsive catalog with search by medicine, generic, code and exact barcode; hardware keyboard-wedge barcode input.
- Counter assignment, company/warehouse isolation, profile item-group restrictions and existing SaaS suspension guard.
- Stock-UOM sales, FEFO batch list, batch stock/expiry/MRP, item discounts when the profile permits them.
- Customer picker, walk-in defaults, split Cash/bKash/Nagad/Card payments and named-customer due sales.
- Server quote and server-calculated taxes/prices; changed totals require reconfirmation.
- Pharmacist-account verification, unknown-category blocking, controlled quantity limits and patient/doctor fields.
- Sales Invoice and POS Invoice modes, native ERPNext validation, stock/accounting lifecycle and unique retry IDs.
- Opening shift, closing balances and native closing reconciliation/consolidation.
- Sales history, receipt reprint and 80 mm PDF printing through the OS print dialog.
- Held carts, secure local cart/outbox persistence, cached product searches and explicit pending/review queue.
- Core navigation labels switch between English and Bangla.

## Scope and operational limits

This implementation does **not** claim full POS Awesome parity. Purchases, supplier payments, returns/quarantine, due collection, reports, administration and advanced pricing/loyalty workflows remain accessible through **Counter → ERPNext workspace**. They are not yet native Flutter screens. Sales use the stock UOM; strip/box conversion UI is not implemented. Camera scanning, prescription-image upload, offline pharmacist PIN switching, controlled-register reports, direct Bluetooth/USB ESC/POS printing and complete Bangla translation are not implemented.

Offline operation currently means cached browsing, saved drafts and durable **unaccepted sale requests**. The app never marks a queued request as a completed invoice. Do not hand over medicines or treat payment as final until ERPNext accepts the request. This is not the previous POS Awesome seven-day offline-authorized selling system. Login/session restoration and shift opening/closing require a connection. Stock, prices, permissions, subscription and pharmacist identity are rechecked on sync. Rejected requests stay visible for review; retry uses the original ID. Do not clear app data/uninstall before syncing pending requests.

Receipts use an on-demand cached Noto Sans Bengali font; first print requires internet. PDF/OS printing is implemented, but Bangla shaping and each actual 58/80 mm printer need device testing. This build defaults to 80 mm and has not been certified against a physical printer.

## Checks and builds

```sh
flutter analyze
flutter test
flutter build web --base-href /assets/pharmacy_bd/mobile/
flutter build apk --debug
# Configure your own Android upload key before a production release.
```

```sh
# From the repository root:
$env:PYTHONPATH = 'pharmacy_bd'
python -m unittest discover -s pharmacy_bd/tests -p test_mobile_rules.py
# Inside bench; rolls document writes back:
bench --site pharmacy-a.localhost execute pharmacy_bd.mobile.test_api.run_smoke
```

Android release signing still uses the generated development key configuration. Configure production signing and complete a real-device acceptance test before distributing a release.
