# Central superadmin panel

Open **http://central.localhost:8000/saas** and sign in as a central-site Administrator or System Manager.

## What you can see

- **Overview:** network sales, checkout collections, invoice counts, stock valuation, daily sales chart, payment mix, top-selling medicines and inventory alerts.
- **Pharmacies:** each pharmacy's performance, connection, subscription and management controls.
- **Sales & invoices:** submitted sales and returns, pharmacy, cashier/user, invoice total and collections at checkout. Click an invoice for its medicines, quantities, prices, batches, warehouses and payment methods.
- **Medicine sales:** quantity sold, returned quantity, net revenue and current stock for each medicine and pharmacy. Quantities use the stock UOM, so selling strips or boxes is converted to the medicine's stock unit.
- **Inventory:** current stock per medicine and warehouse, reserved quantity, valuation and low/out-of-stock filters. Search by medicine name/code and select a pharmacy to filter its warehouses.
- **Plans & billing:** subscription plans, verified manual payment recording and renewal history. These are SaaS payments, separate from the pharmacy's customer sales.
- **Activity log:** recent provisioning, invitations, backups and access changes.

Use the pharmacy selector for one tenant or the complete network. Sales filters include start/end dates, company currency and POS-only/all-sales channels. Inventory always shows the current balance, independent of the selected sales dates. Export page downloads the currently displayed report page as CSV.

## How totals are defined

Only submitted invoices are counted. Drafts and cancelled invoices are excluded. POS Awesome Sales Invoices and ERPNext POS Invoices are supported. Consolidated Sales Invoices are excluded because their original POS Invoices already represent those sales.

- Net sales: invoice totals after returns, including invoice taxes and rounding.
- Gross sales / returns: ordinary invoice totals and the absolute amount of return invoices.
- Medicine revenue: item net amounts before tax. It will differ from invoice totals when tax or rounding applies.
- Collected at checkout: recorded paid amount less cash change, including signed refunds. Subsequent debt settlements are not included. This is not a cashbook or a complete bank reconciliation.
- Credit at checkout: invoice total less recorded collections, write-offs and loyalty redemptions. This is not a live accounts-receivable ledger.
- Stock value: current inventory valuation at cost, not MRP/retail value. Quarantine, damaged and disabled stock/warehouse positions are included; warehouse names remain visible. There is no historical stock reconstruction or profit calculation in this panel.
- Overview low stock: 1-10 stock units per item/warehouse; out of stock is zero or negative. The Inventory report has an adjustable threshold. The overview count is unchanged by that report filter.

Currencies are never converted or silently added together: select the company currency you want to report. Identical item codes in different pharmacies stay separate. Quantities in different UOMs are not added into a misleading network-wide unit total.

The overview caches each pharmacy snapshot for up to 60 seconds. Refresh forces a fresh query; report tables read live data. The update time and reporting coverage are shown. If a pharmacy is offline or its query fails, its figures are excluded and the partial-report warning identifies it, instead of displaying an invented zero.

## Connect and control pharmacies

New pharmacies created in this portal appear in reports automatically when provisioning completes.

**Connect pharmacy** can attach an existing initialized site on this bench/domain. It starts as **Monitoring**: reporting and backups work, but existing logins and subscriptions are preserved. Pharmacy A and Pharmacy B were connected this way for the local trial. Existing managed tenants such as Navana and SaaS Demo remain managed.

Choose **Manage pharmacy → Enable management** and a plan to start a monitoring site's subscription trial and enable suspend/reactivate controls. This changes access policy; expiry/grace rules then apply. New portal-created tenants already have these controls. Management operations are queued and can be followed in Activity log. A suspended site's reports remain visible to the central operator.

Owner invitations need outgoing email. The panel keeps invitation failure separate from pharmacy availability. See [SaaS operations](saas-operations.md) for SMTP, subscriptions, backups and production deployment requirements.

## Security and installation

Reporting APIs require a central-site System Manager. Pharmacy administrators and anonymous callers cannot use them. Only grant central System Manager access to trusted superadmins.

Each reporting connection uses the registered tenant's own database credentials and an enforced read-only transaction, with bounded query timeouts. It checks the site's ownership marker and path before connecting. No root provisioning credential or tenant database password is returned to the browser. Separate connections avoid changing Frappe's active central-site context.

After deploying the app to another bench, run the central site's migration to add the monitoring field:

```bash
bench --site central.localhost migrate
bench build --app pharmacy_bd
```

On this local installation the central schema and assets are already available. For public hosting use the production stack and private database network described in the operations guide. Reporting currently reads colocated sites on one bench; it does not discover arbitrary external servers.

Network tables support browsing the first 2,000 matching records. Select an individual pharmacy for deeper pagination. For a much larger network, background rollups or a dedicated reporting warehouse should replace request-time fan-out.

## Validation

From the project root:

```powershell
$env:PYTHONPATH = "$PWD\pharmacy_bd"
python -m unittest discover -s pharmacy_bd/tests -v
node trial/scripts/test-superadmin-ui.cjs
```

The headless Edge check uses a separate temporary browser profile, removes it afterward, and saves screenshots under `tmp/superadmin-review/`. It checks desktop/mobile layout, views, search, pagination, dialogs and rapid filter changes without creating a customer tenant.

Inside the local Frappe container, from `frappe-bench/`:

```bash
env/bin/python /workspace/trial/scripts/test-superadmin-http.py
env/bin/python /workspace/trial/scripts/test-superadmin-reports.py
env/bin/python /workspace/trial/scripts/test-saas.py
```

The SQL integration check uses temporary, uniquely named rows only on `saas-demo.localhost` and removes them in `finally`. It checks refunds, draft/cancel exclusion, consolidation deduplication, payment change, stock valuation, UOM quantities, currency isolation, invoice details, pagination, literal search and read-only enforcement. It must never be repointed to a customer tenant.
