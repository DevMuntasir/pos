# ERPNext as a replacement for `prescriptoo-pos`: analysis

*Researched 2026-12-19. ERPNext source: `frappe/erpnext` `develop` (17.0.0-dev, commit `8c6e806`); the target is the stable `version-16` branch. Current product: `../prescriptoo-pos` (Flutter POS + NestJS/PostgreSQL + React admin).*

## 1. Summary

ERPNext can replace the NestJS backend and the React admin completely. It does more than they do:

- full accounting
- purchasing and supplier dues
- more than one counter or branch per shop, with stock transfers
- reports, roles and an audit trail

Those are all things the current release lists as out of scope. Most pharmacy rules in `backend/src/domain.ts` map onto standard ERPNext features or small server hooks.

Three things do **not** carry over for free. They are the real cost of switching:

1. **Offline-first selling.** Today a sale is saved locally, signed and synced later, with a 7-day lease. ERPNext's built-in POS is online only.
2. **Native counter apps** (Windows and Android), with PIN switching between cashier and pharmacist. ERPNext runs in a browser.
3. **Bangla UI.** ERPNext has no Bengali translation (`erpnext/locale/` has no `bn.po`). Decided: a per-user Bangla/English switch, so we supply the Bengali strings (section 6).

**Decision (2026-12-19): offline selling is required.** The built-in POS page is therefore ruled out. The counter will be an offline-capable ERPNext POS app. Section 5 recommends **POS Awesome (defendicon/POS-Awesome-V15)**, extended with our pharmacy rules.

## 2. Architecture

```
Central  (one Frappe site, "catalog + tenants")
  ├─ Central medicine catalog (Generic, Brand Item, Dosage Form, Manufacturer)  ← MedEx data
  └─ Pharmacy registration (drug license, PCB reg.), site provisioning, suspension

Per pharmacy  (one Frappe site per shop/chain, all on one bench = multi-tenant)
  ├─ ERPNext (stock, buying, selling, accounts) + pharmacy_bd app
  ├─ POS Awesome (offline counter, browser/PWA or Electron), see section 5
  └─ Owner and manager use the ERPNext desk instead of the React admin
```

- **One site per pharmacy**, not one company per pharmacy on a shared site. Frappe gives each site its own database, which is real isolation, like the current "another shop's record/file access is refused" check. Isolating companies inside one site relies on user permissions and leaks easily through reports.
- **Central catalog:** shop sites pull Item/Generic records from the central site through a scheduled sync in `pharmacy_bd`. Shops can still add their own items.
- **Database:** ERPNext needs **MariaDB**. Its PostgreSQL support is not production grade, so the current PostgreSQL backups and PITR runbook must be redone as MariaDB backups (`bench backup` + binlog), or we use Frappe Cloud.

## 3. Feature mapping: current POS → ERPNext

✅ = standard, configuration only · 🔧 = small `pharmacy_bd` code (fields, hooks, a report) · 🧱 = real build work

### Catalog and stock

| Current feature (`domain.ts`, docs) | ERPNext |
|---|---|
| Product: name, generic, strength, form, manufacturer, barcode | ✅ Item (Brand = manufacturer, Item Barcode) + 🔧 custom fields `generic` (Link), `strength`, `dosage_form`, `cold_chain`, `storage`, `shelf` |
| Category `otc / prescription / antibiotic / unknown / controlled` | 🔧 Select field on Item + sales hook (below) |
| Base unit + `stripSize` / `boxSize` | ✅ Item UOM conversions (Pcs → Strip → Box). "One strip + extra pieces" means two cart lines, or 🔧 a custom quantity input |
| CSV/XLSX import, 10k rows, preview, abort on any error | ✅ Data Import (has a preview and validation). 🔧 A dedicated import using the existing templates is friendlier because it handles the UOM child rows |
| Central catalog | 🧱 Central site + sync job (section 2) |
| Low-stock threshold | ✅ Item Reorder levels → Material Request |
| Purchase: batch, expiry, bonus, line cost, MRP, attachment | ✅ Purchase Receipt / Purchase Invoice with batch and expiry. 🔧 a `bonus_qty` field: the hook adds bonus to the quantity and spreads the cost over it. 🔧 a `mrp` field on Batch + an Item Price for each batch. ✅ Attachments |
| Opening stock | ✅ Stock Reconciliation (with batch and expiry) |
| FEFO batch picking | ✅ Stock Settings → Pick Based On = **Expiry**; expired batches are excluded (`controllers/queries.py:825`) |
| Lot status: available / quarantine / recalled / damaged | ✅ Separate warehouses: **Sellable** (the only one the POS Profile uses), **Quarantine**, **Damaged**. Recall = disable the Batch (`Batch.disabled`) + move it to Damaged |
| Stock count with negative difference | ✅ Stock Reconciliation |
| Cost of each lot (gross profit by lot) | ✅ `Batch.use_batchwise_valuation` + the Gross Profit report |

### Selling

| Current feature | ERPNext |
|---|---|
| Name/barcode search → qty → payment | ✅ Point of Sale page (keyboard-wedge scanners work) |
| Walk-in sale with no customer details | ✅ Default "Walk-in" customer on the POS Profile |
| Split payment (cash + bKash/Nagad), received cash and change | ✅ Several Modes of Payment, change amount |
| Credit sale (due), due collection | ✅ `allow_partial_payment` on POS Profile → customer outstanding → Payment Entry. ✅ Accounts Receivable |
| Item and invoice discount | ✅ Pricing Rules, `allow_discount_change`, invoice discount |
| Block price above MRP | 🔧 Validate hook: `rate ≤ batch MRP` |
| Rx/antibiotic/unknown needs pharmacist verification; controlled (now: allowed with a register, section 6); unknown must be classified first | 🔧 Validate hook. 🔧 Pharmacist PIN unlock using the POS Awesome offline grant; the invoice records `rx_verified_by` (section 5) |
| Prescription attachment | 🔧 `prescription` Attach field on the invoice (POS Settings → invoice fields) |
| Tax default 0, VAT included in MRP | ✅ Sales Taxes template with "Included in Print Rate" |
| Return against the original invoice, reduce due first and refund the rest | ✅ POS return (`return_against`) + credit note against the outstanding amount |
| Returned medicine goes to quarantine, inspected, then released | 🔧 A hook sends return stock to the Quarantine warehouse. A "Release" action = Stock Entry Quarantine → Sellable, allowed only if the batch is unexpired |
| 58/80 mm Bangla receipt with batch and expiry; reprint is the same invoice | ✅ Custom Jinja Print Format with a Bangla font. 🔧 Silent printing through QZ Tray |

### Money and compliance

| Current feature | ERPNext |
|---|---|
| Cash open/close with count and note | ✅ POS Opening / Closing Entry |
| Expenses (paid from the drawer) | 🔧 "Shop Expense" doctype → Journal Entry. 🧱 Including it in the POS closing cash count |
| Operating profit | ✅ Profit & Loss |
| Supplier dues, supplier payment, supplier return | ✅ Purchase Invoice, Payment Entry, Purchase Return (debit note), Accounts Payable |
| Antibiotic register | 🔧 Script Report on invoice items where category = antibiotic |
| Refrigerator temperature log | 🔧 "Temperature Log" doctype + a daily reminder |
| Roles owner / manager / cashier | ✅ Roles + permissions (custom roles: Pharmacy Owner, Pharmacist, Cashier) |
| Drug License, PCB registration | 🔧 Fields on Company / central tenant record |

### Platform

| Current feature | ERPNext |
|---|---|
| Admin registers a pharmacy, activation code | 🧱 Central site: Pharmacy record → script creates the site (`bench new-site` + install apps + setup wizard), owner invite email |
| Suspend a shop | ✅ Disable or suspend the site (bench/Frappe Cloud) |
| Device activation, lease, lost device | 🟡 POS Awesome offline grants (1–168 h) + Frappe sessions and "log out all sessions"; a lost device = disable the user/grants |
| Offline sale + outbox + idempotent retry + review queue for rejected items | ✅ With POS Awesome (section 5), not with the built-in POS |
| Owner web reports | ✅ Desk workspaces, dashboards, standard reports |
| Backup / restore drill | ✅ `bench backup --with-files`, restore to a scratch site. The runbook has to be rewritten for MariaDB |

**What we gain:** multi-counter and multi-branch per shop, stock transfers, real double-entry accounting, purchase orders, an audit trail on every document, permissions, and most reports for free.

## 4. The `pharmacy_bd` Frappe app

| Kind | Items |
|---|---|
| Doctypes | Generic, Dosage Form, Drug Class, Temperature Log, Shop Expense, (central) Pharmacy Tenant |
| Custom fields (fixtures) | Item: generic, strength, dosage_form, category, cold_chain, storage, shelf, dgda_reg_no. Batch: mrp. Purchase Receipt Item: bonus_qty. POS/Sales Invoice: prescription, doctor, rx_verified_by |
| Hooks (`doc_events`) | Purchase Receipt `validate` (bonus/cost/MRP → Item Price per batch). POS/Sales Invoice `validate` (category rules, MRP cap, Rx verification). `on_submit` for returns (send to Quarantine). Release from quarantine |
| POS UI (`page_js` for `point-of-sale`) | Pharmacist verify dialog, show generic alternatives, expiry and MRP in the cart, near-expiry badge |
| Reports | Near-expiry (30/60/90 days), antibiotic register, sales by generic, dead stock, daily cash summary |
| Setup | An `after_install` script that creates the warehouses, roles, Modes of Payment (Cash/bKash/Nagad/Card), the POS Profile, Stock Settings (FEFO, no negative stock), the tax template and the print format, so every new pharmacy site is ready to use |
| Sync | Central catalog pull job; MedEx import script |
| Translation | `bn.po` for our own app + the POS page strings (the ERPNext core strings the cashier sees) |

## 5. Front end: an offline POS (decided: offline is required)

The built-in Point of Sale page is online only, so it is ruled out. I read the source of the two actively maintained offline POS apps for ERPNext (both cloned 2026-12-19). The original `yrestom/POS-Awesome` was last updated in Feb 2024 and stops at v14, so it is not a candidate.

| | **POS Awesome** (`defendicon/POS-Awesome-V15`) | **X POS** (`kodlyft/xpos`) |
|---|---|---|
| ERPNext versions | v15 and v16 | v16 (`version-16` branch); `develop` is a breaking v3 |
| License | GPLv3 (same as ERPNext) | MIT |
| Stack | Vue, Frappe app, PWA + **Electron** desktop (`electron/`) | Vue/TypeScript, PWA only in v3 (Electron dropped) + **Android app** (`mobile/`) |
| Offline sale queue | IndexedDB outbox, idempotency keys, recovery after a browser restart (`frontend/src/offline/`) | IndexedDB queue with stable sale ids; states pending / failed / refused-review / price-review |
| **Batch + expiry offline** | ✅ The item cache carries `batch_no_data` with `expiry_date`, `batch_qty` and **`batch_price`**. Expired batches are already removed (`api/item_processing/details.py:59-79`). FEFO selection can work offline | ❌ The batch list comes from the online `get_item_detail` call only. Offline it falls back to basic item data with no batches (`stores/itemStore.ts:300-325`). Batch scans are "online only" (docs `16-offline-mode.md`) |
| Cashier / pharmacist switch offline | ✅ Per-user PIN with **signed, encrypted offline grants**, valid 1–168 h (≈ our 7-day lease). Each queued invoice keeps the real cashier and the sale time (`docs/OFFLINE_CASHIER_UPGRADE.md`) | ❌ Signing in needs the network |
| Credit (due) sale offline | 🟡 Customers, payments and (optional) customer-credit replay are allowed offline; must be tested | ❌ "Credit sales and part payments" are never offline |
| Returns offline | 🟡 The offline path accepts `is_return` invoices (skips the local stock check); must be tested | ❌ Never offline |
| Shift open/close | Needs the network | Needs the network |
| Bangla | `translations/bn.csv` (~1.3k strings) | `bn.po`: 1,700 strings, only ~10% translated |
| Extra | Purchase orders/receiving from the POS, supervisor role, dashboard, WhatsApp receipts, printing guide | Strong sync status UI, reports, cart tabs, Android selling |
| Risk | Very active, many open branches (fast churn). A large codebase to extend | Younger. The v3 rewrite is in progress. It lacks the offline features we need most |

**Recommendation: POS Awesome (V15 fork) as the counter app.** It is the only one of the two that matches what pharmacy counters do offline today:

- FEFO batch picking with expiry and the batch price
- switching between cashier and pharmacist by PIN
- a time-limited offline lease
- desktop packaging (Electron) for Windows counters

X POS is the fallback if POS Awesome fails the spike. To use it, we would have to add batch caching ourselves.

### How the pharmacy rules work with an offline POS

All rules run **in two places**:

1. **On the server (the authority):** `pharmacy_bd` `validate` hooks on POS/Sales Invoice. Every synced sale passes them, however late it arrives.
2. **In the POS Awesome client (a small extension or a fork patch),** so the cashier is stopped *before* the medicine leaves the counter:
   - The item cache carries `category` (otc / prescription / antibiotic / unknown / controlled) and the batch MRP.
   - Controlled and unknown items are blocked locally.
   - Prescription and antibiotic lines need a pharmacist's PIN unlock (the POS Awesome offline grant). Their user is stamped as `rx_verified_by`. The server accepts this only if the grant signature is valid and was valid at the sale time.
   - The rate cannot go above the batch MRP. Batches that expire before the sale date are never offered (POS Awesome already filters these when it builds the cache, but a long offline period means the client must check again on the sale date).

**Offline risks to accept or limit:**
- Cached stock can be stale: two counters or a long offline period can oversell a batch. At sync the server will refuse the sale or assign another batch. These sales go to a review queue, like today's "permanent rejection" list.
- Limit the offline time with the grant duration (decided: 168 h = 7 days) and keep the "last sync" alert in the owner dashboard.
- Opening and closing a shift need the network, so a shop that is offline at the end of the day must close the next morning.

### What happens to `prescriptoo-pos`

Nothing from it is reused at runtime. Its value is the **specification**: `domain.ts` rules, the CSV templates and the acceptance checklist in `PILOT-AND-RECOVERY.md` become the test plan for the ERPNext version.

## 6. Decisions (2026-12-19)

| # | Question | Decision | What it means for the build |
|---|---|---|---|
| 1 | Offline | **Required** | POS Awesome as the counter app (section 5) |
| 2 | Language | **The user can switch between Bangla and English** | Frappe stores a language per user (*My Settings → Language*). `pharmacy_bd` adds a one-click **বাংলা / English** toggle to the desk navbar and the POS. We have to supply the Bengali strings ourselves: ERPNext core has no `bn.po`, POS Awesome has a partial `bn.csv` (~1.3k lines) to complete, and our own app gets a full `bn` translation. Receipts and print formats use `{{ _("...") }}` with the customer's/user's language, plus a Bangla font |
| 3 | Tenancy | **Many pharmacies (SaaS)** | One bench, **one site per pharmacy** (own database), and a central site for the catalog and tenant registration. `pharmacy_bd` provides a provisioning script: `bench new-site` → install erpnext, posawesome and pharmacy_bd → run setup (company, warehouses, roles, payment methods, POS Profile, print formats) → invite the owner. Suspending a pharmacy = disabling its site |
| 4 | Hosting | **Own VPS, Docker** | `frappe_docker` with many sites behind Traefik/nginx (one DNS name per pharmacy, e.g. `shop.prescriptoo.com.bd`), one MariaDB server, Redis, and workers shared by all sites. Backups: `bench backup --with-files` per site + MariaDB binlog, copied off the machine (rewrite of `PILOT-AND-RECOVERY.md` for MariaDB) |
| 5 | Devices | **Windows PCs, Android, any browser** | Windows: POS Awesome **Electron** app (silent printing) or Chrome. Android: Chrome, installed as a PWA. Everything else: browser. Offline needs HTTPS (Web Crypto for the PIN grants) |
| 6 | Printers | **80 mm USB thermal, 58 mm thermal, A4** | 3 print formats (80 mm, 58 mm, A4) with Bangla/English. Windows: Electron or **QZ Tray** for silent printing (POS Awesome already ships `services/qzTray.ts`). Android 58 mm Bluetooth: the browser print dialog, or the RawBT app for raw ESC/POS. **Must test each printer model during the trial** |
| 7 | Maximum offline time | **7 days** | POS Awesome's *Offline Cashier Access Duration* = **168 h** (its maximum, so exactly our limit). The owner dashboard shows each counter's last sync time. Stock-accuracy risk is higher: schedule a sync reminder every day |
| 8 | Existing data | **Start clean** | No migration from `prescriptoo-pos`. Onboarding = central catalog + a shop product import (CSV template) + opening stock (Stock Reconciliation with batch/expiry) |
| 9 | Controlled medicines | **Allow, with a register** | See below |

### Controlled medicines with a register

New pieces in `pharmacy_bd`:

- **Item:** `category = controlled` + an optional *max quantity per sale*.
- **Sale rules (client + server):**
  - Every controlled line requires a **Prescription** record with patient name and phone, doctor name and **BMDC registration number**, the prescription date and an image.
  - A **Pharmacist** must verify it by PIN.
  - The quantity must be within the limit.
  - No walk-in customer: a customer record is required.
- **Controlled Drug Register:** a submitted document per dispensed line, created by the server on invoice submit. It holds the date, invoice, item, batch, quantity, patient, doctor, prescription and pharmacist. It cannot be edited after submit, and a cancel is recorded, not deleted. There is also a printable register report with the running balance per item (received − dispensed − returned/destroyed).
- **Purchases and destruction:** controlled receipts and damaged/expired write-offs are recorded in the register too.
- **Offline:** allowed, because a pharmacist PIN plus a prescription photo can be captured offline. The server creates the register entry when the sale syncs and refuses the sale if anything is missing (it then goes to review).
- **Legal check needed:** the exact register format and record-keeping rules (DGDA / Department of Narcotics Control) must be confirmed before go-live. The fields above are a starting point, not legal advice.

## 7. Suggested next step: a 2–3 week spike

1. ERPNext v16 + POS Awesome (V15 fork, latest release tag) + an empty `pharmacy_bd` app on `frappe_docker`, with **two pharmacy sites + one central site** on one bench, to prove the multi-site setup.
2. Configure as in section 3:
   - FEFO
   - Sellable / Quarantine / Damaged warehouses
   - batch MRP in Item Price
   - Cash/bKash/Nagad payment methods
   - a tax-inclusive template
3. Import about 500 MedEx items with UOMs (Pcs/Strip/Box) and opening stock with batch and expiry.
4. Server hooks: the category rules, the MRP cap, returns sent to quarantine.
5. Run the **offline** acceptance steps from `PILOT-AND-RECOVERY.md`. Pull the network cable, then:
   - make sales, a credit sale and a return
   - switch to the pharmacist by PIN
   - force-close and reopen the app
   - reconnect and check for no duplicates, correct batches and correct dues
   - keep one counter offline for several days (simulate the 7-day limit) and check what the server refuses at sync
6. Sell a controlled medicine offline with a prescription and pharmacist PIN, and check that the register entry is created at sync.
7. Bangla/English toggle on the counter and in the back office. Print a Bangla receipt on 80 mm (Windows, Electron/QZ Tray), 58 mm (Android) and A4.
8. Write the result as go/no-go for POS Awesome. Fall back to X POS (and add batch caching) if it fails.

### Progress (details in `../trial/README.md`)

| Step | Status |
|---|---|
| 1. Bench + 3 sites | ✅ 2026-12-20: Frappe 16.67.1, ERPNext 16.64.0, POS Awesome 15.37.0; central + pharmacy A + pharmacy B, each through the setup wizard (BDT, July–June FY) |
| 2. Configuration | ✅ pharmacy A (scripted in `pharmacy_bd.setup.*`): FEFO, 3 warehouses, Pcs/Strip/Box, Cash/bKash/Nagad/Card, MRP list, POS Profile with 168 h offline access |
| 3. Import + opening stock | ✅ 482 MedEx items, 964 batches (near-expiry + long-dated) |
| First online sale | ✅ FEFO picked the near-expiry batch; invoice, stock and GL correct. **Bug found and fixed:** POS Awesome ignores `Item Price.batch_no` and overcharged above the batch MRP; batch MRP now mirrors into `Batch.posa_batch_price` |
| Prescriptoo branding + MVP-only UI | ✅ logos, names and 42 UI strings rebranded; non-MVP modules, sidebar entries and workspace blocks hidden per role (admin / pharmacy / cashier) |
| 4. Server hooks (category rules, MRP cap, returns to quarantine) | ⏳ next |
| 5–7. Offline, controlled register, language/printing | ⏳ |

## Sources

- ERPNext: <https://github.com/frappe/erpnext>, <https://frappe.io/erpnext>, v16: <https://frappe.io/erpnext/version-16>
- Pharmacy on ERPNext (official, old): <https://docs.frappe.io/erpnext/v13/user/manual/en/healthcare/setup_pharmacy>
- POS Awesome V15/V16 fork: <https://github.com/defendicon/POS-Awesome-V15> (original, stale: <https://github.com/yrestom/POS-Awesome>) · X POS: <https://github.com/kodlyft/xpos> · POSNext: <https://cloud.frappe.io/marketplace/apps/posnext>
- Offline POS discussion: <https://discuss.frappe.io/t/pos-offline-mode-erpnext-14-or-15/121783/2>
