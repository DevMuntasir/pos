# Pharmacy ERP trial (local)

This is a local development bench for the spike described in
[`../docs/erpnext-pharmacy-pos-analysis.md`](../docs/erpnext-pharmacy-pos-analysis.md) §7. **It is not for production.**

| Part | Version |
|---|---|
| Frappe / ERPNext | `version-16` branch |
| POS Awesome | `defendicon/POS-Awesome-V15` tag `15.37.0` |
| pharmacy_bd | `../pharmacy_bd`, symlinked into the bench, so edits take effect without copying |
| MariaDB 11.8, Redis | Docker services |

## Sites (multi-tenant, one database each)

| Site | Apps | Role |
|---|---|---|
| http://central.localhost:8000 | erpnext, pharmacy_bd | Central catalog and pharmacy registration |
| http://pharmacy-a.localhost:8000 | erpnext, posawesome, pharmacy_bd | Test pharmacy A |
| http://pharmacy-b.localhost:8000 | erpnext, posawesome, pharmacy_bd | Test pharmacy B |

`*.localhost` resolves to 127.0.0.1 in browsers, so no `/etc/hosts` changes are needed. You log in as `Administrator`. The password is `ADMIN_PASSWORD` in `trial/.env`, a local file that is generated once and gitignored. Instead of typing it, you can get a one-time login link:

```bash
docker compose exec -e BROWSER=echo frappe bash -lc 'cd frappe-bench && bench --site pharmacy-a.localhost browse --user Administrator'
```

Each site has been through the setup wizard: a company (Prescriptoo Central / Pharmacy A / Pharmacy B), BDT, Asia/Dhaka, and a July–June fiscal year (2026-2027). This is done by `pharmacy_bd.setup.site.complete_setup`.

POS Awesome opens at `/app/posapp` on a pharmacy site.

## Pharmacy A configuration

Run this once after `setup-bench.sh`. It is safe to rerun, and it loads the opening stock only once:

```bash
docker compose exec frappe bash scripts/configure-pharmacy-a.sh
```

| What | Value |
|---|---|
| Stock Settings | batches on, batch fields on rows, **FEFO** (pick by Expiry), auto batch on outward, **no negative stock**, default UOM Pcs |
| Warehouses | `Sellable - PHA` (the only one the POS sells from), `Quarantine - PHA`, `Damaged & Expired - PHA` |
| UOMs / groups | Pcs, Strip, Box, Bottle, Tube. Item groups under *Medicines*: Tablet & Capsule, Liquid, Injection, Topical, Other Medicine |
| Payments | Cash, bKash, Nagad (type Phone), Card. Each has its own account |
| Prices | Selling price list **MRP** (BDT), with one Item Price per item (the base MRP). A different MRP per batch lives on `Batch.mrp` |
| Customer | `Walk-in Customer` (POS default) |
| Medicines | **482 items** from `data/medex-sample.json` (exported by `scripts/export_medex_sample.py`): Strip/Box UOM conversions, generic, strength, form, manufacturer and **category** (trial classification: 433 prescription, 28 antibiotic, 13 controlled, 8 otc) |
| Opening stock | 2 batches per item: `-N` expires in 75 days (near expiry), `-L` in 18 months. Every 10th item's `-L` batch has a 10% higher MRP. Invented quantities, cost = 80% of MRP |
| POS Profile | `Counter 1 - PHA`: Sellable warehouse, MRP list, credit sales allowed, rate change off, POS Awesome auto-batch, **168 h offline cashier access and cache** |
| Users | `cashier@pharmacy-a.test` and `pharmacist@pharmacy-a.test` (adds the Pharmacist and POS Awesome Supervisor roles). Passwords and POS PINs are in `trial/.env` |

To sell as the cashier, get a login link with `bench --site pharmacy-a.localhost browse --user cashier@pharmacy-a.test` (see above). Open the shift, then unlock the POS with the cashier PIN.

### Verified on 2026-12-20

- The opening shift opens, the cashier PIN unlocks the POS, and the catalog loads all 482 items with stock and MRP.
- **FEFO:** a sale took the near-expiry batch (`MX-647-N`) automatically.
- **Posting:** Sales Invoice `ACC-SINV-2026-00001` was submitted. 10 units left `Sellable - PHA` from batch `-N`, and the GL shows Cash ৳60, Sales ৳60.50, ৳0.50 round-off, and COGS posted.
- **Batch MRP:** after the fix below, batch `-N` sells at ৳5.50 and switching the line to batch `-L` sells at ৳6.05.

### Found and fixed: overcharging above batch MRP

POS Awesome ignores ERPNext's batch-specific Item Price (`Item Price.batch_no`). It applied the ৳6.05 price of batch `-L` to the whole item, so the first sale charged ৳6.05 for batch `-N`, whose MRP is ৳5.50. That invoice stays in the test data as a record of the bug. POS Awesome prices batches from its own field, `Batch.posa_batch_price`. Fix in `pharmacy_bd`:
- the Batch `validate` hook copies `Batch.mrp` into `posa_batch_price`;
- the loader no longer creates batch-specific Item Prices;
- `pharmacy_bd.batch.repair_batch_prices` fixed the sites loaded before the fix.

The server-side **MRP cap** rule (next step) is still needed as the safety net.

## Known environment fixes (already in compose.yml)

- **DNS:** Docker's embedded DNS dropped lookups during yarn installs, so the `frappe` container uses `1.1.1.1`/`9.9.9.9` directly.
- **socket.io:** socket.io checks sessions by calling the web server by site name, and `*.localhost` does not resolve inside the container. Each site is mapped to `127.0.0.1` in `extra_hosts`. **Add a line there for every new site.**
- **Slow network:** the setup script raises the yarn timeout, limits parallel downloads, and skips the Electron binary download.

## First-time setup

```bash
cd trial
docker compose up -d
docker compose exec frappe bash scripts/setup-bench.sh   # 15–30 min the first time
```

## Daily use

```bash
docker compose up -d
docker compose exec frappe bash -lc 'cd frappe-bench && bench start'
```

Stop with Ctrl+C, then run `docker compose stop`. Running `docker compose down -v` **deletes the databases**.

## Useful commands (inside the container, in `frappe-bench/`)

```bash
bench --site pharmacy-a.localhost migrate          # after changing pharmacy_bd doctypes/fixtures
bench --site pharmacy-a.localhost console          # Python shell
bench --site pharmacy-a.localhost backup --with-files
bench build --app pharmacy_bd                      # after changing JS/CSS
```

## Prescriptoo branding

The UI shows **Prescriptoo** instead of ERPNext / Frappe / POS Awesome. Everything lives in `pharmacy_bd` (no edits to ERPNext, Frappe or POS Awesome) and is reapplied on every `bench migrate`:

| Where | How |
|---|---|
| Browser tab title, login page, splash, favicon, website footer | Website Settings (`pharmacy_bd/branding.py → apply_branding`) |
| Desk logo, desktop app icons | Navbar Settings logo + `public/css/branding.css`, which swaps the ERPNext/Frappe logo images |
| UI text ("ERPNext Settings", "Get to know ERPNext", …) | `translations/en.csv`: 42 English overrides generated from the apps' string catalogues |
| Help menu | the "Frappe Support" link is hidden |
| POS screen | POS Awesome's own brand fields on the POS Profile: "Prescriptoo POS" + logo |

Logo files are in `pharmacy_bd/public/images/` (made from `prescriptoo-client/apps/admin/public/logo.png`).

Kept on purpose: names of other products (Frappe CRM, Frappe Cloud, …), the "About" dialog and "© Frappe Technologies" lines, since those carry the GPL notices of the open-source apps. URLs (`/desk/posawesome/...`) and internal doctype names are unchanged.

After upgrading Frappe or ERPNext, regenerate the text overrides:

```bash
docker compose exec frappe bash -lc 'cd frappe-bench && bench --site pharmacy-a.localhost execute pharmacy_bd.branding.make_brand_translations'
```

## MVP-only UI

Everything outside the MVP is hidden from the desk. It is done in `pharmacy_bd/mvp_ui.py` and reapplied on every `bench migrate`. Only navigation is hidden: permissions are unchanged, so links, reports and direct URLs into a hidden area still work.

| User | Module Profile | Sees |
|---|---|---|
| Administrator, System Managers | Prescriptoo Admin | the MVP apps + system tools (Build, System, Email) |
| Owner / pharmacist (default for new users) | Prescriptoo Pharmacy | Selling, Stock, Buying, Accounts, Prescriptoo POS, Printing, Data Import, Users, company setup |
| Cashier | Prescriptoo Cashier | Prescriptoo POS, Selling, Stock; lands on the POS workspace |

What is hidden:
- **Whole modules:** Manufacturing, Projects, CRM, Assets, Quality, Support, Subcontracting, Maintenance, Telephony, Regional, Website, Workflow, Automation, Integrations and other tooling.
- **Sidebar entries** in the modules that stay, such as Quotation, Sales Order, Delivery Note, ERPNext's own POS, RFQ, budgets, banking, serial numbers and variants. This uses the site-wide sidebar layer ("edit sidebar for everyone"), so ERPNext's own sidebars are untouched.
- **Workspace home pages:** onboarding checklists, Sales Order and Delivery charts, and report-card links to hidden features. The cards are rebuilt from ERPNext's own every time, so upgrades still arrive.
- The "Delete Demo Data" menu item.

To bring something back, remove it from the lists in `mvp_ui.py` and run `bench migrate`. To apply the change without a migrate:

```bash
docker compose exec frappe bash -lc 'cd frappe-bench && bench --site pharmacy-a.localhost execute pharmacy_bd.mvp_ui.apply_mvp_ui'
```

Known gap: the Setup sidebar still lists Email Account and the other email setup links, because the Setup sidebar layer is shared with the admin.
