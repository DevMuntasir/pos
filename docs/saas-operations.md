# Pharmacy SaaS administration

The redesigned [superadmin panel](superadmin-panel.md) adds centralized pharmacy sales, medicine, invoice and inventory reporting while retaining these tenant management workflows.

## Local portal

Open http://central.localhost:8000/saas and log in using the central site's Administrator or a System Manager. The pharmacy sites reject these management APIs, including their own System Managers. The portal is private, not a public signup page.

For another installation of this local trial, run from `trial/`:

```powershell
& "$env:ProgramFiles\Docker\Docker\resources\bin\docker.exe" compose exec frappe bash scripts/enable-saas.sh
```

The first-time bench setup invokes this script too. Existing pharmacy-a and pharmacy-b remain unmanaged examples; they are not silently adopted or suspended. The portal only controls sites it creates and owns.

1. Open Plans and pricing. Set your own monthly BDT price. Starter's initial zero price is a placeholder and cannot accept paid renewals.
2. Create a pharmacy using an unused lowercase subdomain, owner email, company abbreviation and a plan.
3. Follow Recent operations. A long-queue worker creates its database, installs the apps, configures company/warehouses/payments/POS, and creates the owner. Trial time starts when setup completes. No demo catalog, stock or cashier PIN is invented.
4. Configure outgoing SMTP before inviting owners. If SMTP is absent, the pharmacy remains active and shows an invitation error; configure SMTP and choose Invite owner. Invitations use Frappe's expiring password-reset flow; no default owner password is shared.
5. Confirm a customer's payment independently. Record the unique provider/bank reference, number of months and exact plan amount. A payment extends the later of today or the existing paid-through date. Duplicate references are rejected. A subscription update is queued atomically with the payment.
6. After expiry the tenant becomes Past Due for the configured grace period, then Suspended. Every managed-site request checks expiry independently of scheduler execution. Manual suspension overrides a paid renewal until you choose Reactivate.
7. Change plan preserves the existing paid-through date. The next payment uses the new price. There is no proration or automated charge.
8. Back up queues a full database/files backup inside that tenant's private backups directory. A daily task also queues tenant backups. Off-site copying, retention monitoring and restore drills must be configured by the operator.

A pharmacy owner has System Manager access on their isolated pharmacy database, never the central database. Use a separate, named central operator account for daily administration. Do not grant central System Manager access to customers. Disable developer features/server scripts in production; a shared bench is a shared application trust boundary, not a separate OS sandbox per customer.

## What is implemented

- Central-only SaaS Plan, Pharmacy Tenant, SaaS Payment and SaaS Provisioning Job records.
- Authenticated responsive portal, POST/CSRF-protected mutations, plan creation/editing, tenant creation, plan changes, manual renewal ledger, invite, backup, suspend/reactivate and failed-setup retry.
- Fixed-argument background provisioning, ownership claims, unique hostname validation, random Administrator credentials, checkpointed installation and separate owner accounts.
- Subscription expiry and grace checks, session revocation on suspension, hourly reconciliation, daily backup queueing, and operation history.
- Existing pharmacy setup and branding hooks reused; tenant application code remains shared while each site has a separate database and files.

## Production configuration

The current Docker bench is a development environment. Do not expose port 8000 or its debugger to the internet. Deploy a supported production Frappe stack with a web process, websocket process, scheduler, Redis and workers consuming long/default/short queues. Restrict database/Redis access to the private network. Pin application and container versions, and roll out migrations with backups.

On the production central site set:

```bash
bench --site admin.example.com set-config saas_central 1
bench --site admin.example.com set-config saas_tenant_domain example.com
bench --site admin.example.com set-config saas_url_scheme https
bench --site admin.example.com execute pharmacy_bd.saas.install.install
bench --site admin.example.com migrate
bench --site admin.example.com enable-scheduler
```

Do not set `saas_central` globally: that would expose central management on tenant sites. Do not set the local `saas_public_port` on production sites. Configure the provisioning database credential via the central site's protected `saas_db_root_password` setting or the worker's `DB_ROOT_PASSWORD` environment. Provisioning uses a fixed `bench new-site` command; this credential must never enter frontend forms or public logs. Bench command-line credentials are visible to trusted users in the same OS/container; isolate the worker and operator access accordingly. The development fallback reads the local `trial/.env`.

Configure wildcard DNS `*.example.com` and a wildcard TLS certificate. Your reverse proxy must route the hostname to the correct Frappe site and **overwrite** `X-Frappe-Site-Name` using the validated hostname, rather than forwarding a caller-supplied value. Do not expose the upstream web port. Configure Socket.IO to call the internal web service with the original site header; this checkout already supports `webserver_host` and `webserver_port`. The local enable script uses loopback so new tenant names need no per-tenant `/etc/hosts` change. Validate this behavior when upgrading Frappe.

Set up SMTP through protected bench email configuration (for example `mail_server`, `mail_port`, `mail_login`, `mail_password`, `use_tls` and `auto_email_id`) or tenant Email Accounts. Test delivery and a complete invitation/password setup in your deployment. Never commit SMTP/database credentials.

Use encrypted off-site backups, capacity alerts and a documented restore/export process. Full backups can contain sensitive customer data and must only be delivered to an authorized owner. The portal does not delete sites or databases. Suspended customers can contact the operator for a data export.

Offline POS clients may keep working from cached data while disconnected. Server suspension blocks new online requests and synchronization, not previously downloaded data. Set shorter offline access windows or disable offline selling if your commercial policy requires immediate access revocation.

## External work still required before public sales

- Actual hosting/domain/TLS configuration, monitoring, off-site storage and a restore drill.
- SMTP credentials and verified invitation delivery.
- A selected payment provider and merchant credentials for automatic collection, signed webhook verification, refunds and tax invoices. This implementation intentionally supports verified manual payment recording; it does not pretend to collect money.
- Customer terms, privacy/retention policy, component license review and a support process.
- Public customer signup, automated tax billing, multi-location plan quotas and usage metering are not part of this administrator-led pilot. Plans currently set billing/trial/grace parameters; their descriptions do not enforce feature limits.

## Verification

Pure validation and billing-boundary tests from the project root:

```powershell
$env:PYTHONPATH = "$PWD\pharmacy_bd"
python -m unittest discover -s pharmacy_bd/tests -v
```

Read-only HTTP checks inside the container:

```bash
cd /workspace/trial/frappe-bench
env/bin/python /workspace/trial/scripts/test-saas.py
```

Adding `--provision` creates or reuses a retained local `saas-demo.localhost` pharmacy and a Pilot plan for end-to-end validation. It is for this local trial only. Add `--lifecycle` to test demo payment renewal, duplicate references, immediate suspension/reactivation, expiry enforcement, full backups and invitation status. This records clearly marked DEMO-TEST payments on the demo tenant; no money is collected. No customer data is deleted by the checks.

Provisioning failures appear in Recent operations and on the tenant row. Correct configuration and use Retry setup. SMTP errors on active tenants use Invite owner instead. Do not delete a site's ownership claim or config to force a retry; investigate partial installation first. If a worker is terminated mid-operation, its job may remain Running: check RQ and child processes, then have an operator mark the abandoned provisioning job Failed before retrying. Automatic retries never delete a partial database.
