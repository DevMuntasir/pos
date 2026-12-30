"""Authenticated central administration. All mutations require POST and CSRF validation."""
import re
import secrets
import frappe
from frappe.utils import add_days, add_months, getdate, today, validate_email_address
from pharmacy_bd.saas.rules import site_name, money


def authorize():
    if not frappe.conf.get("saas_central"):
        frappe.throw("Tenant administration is only available on the central site.", frappe.PermissionError)
    if frappe.session.user == "Guest" or "System Manager" not in frappe.get_roles():
        frappe.throw("System Manager access required.", frappe.PermissionError)


def tenant_doc(name):
    authorize()
    return frappe.get_doc("Pharmacy Tenant", name)


@frappe.whitelist()
def dashboard():
    authorize()
    return dict(tenants=frappe.get_all("Pharmacy Tenant", fields=["name", "pharmacy_name", "site_name", "owner_email", "plan", "status", "subscription_end", "last_error", "manual_suspension", "invitation_status", "invitation_error", "reporting_only"], order_by="creation desc"),
        plans=frappe.get_all("SaaS Plan", fields=["name", "monthly_price", "currency", "trial_days", "grace_days", "enabled", "description"]),
        jobs=frappe.get_all("SaaS Provisioning Job", fields=["name", "tenant", "action", "status", "step", "error", "creation"], order_by="creation desc", limit_page_length=30),
        payments=frappe.get_all("SaaS Payment", fields=["tenant", "reference", "amount", "currency", "months", "period_end", "paid_on"], order_by="creation desc", limit_page_length=30),
        domain=frappe.conf.get("saas_tenant_domain", "localhost"))


@frappe.whitelist(methods=["POST"])
def save_plan(plan_name, monthly_price, trial_days=14, grace_days=7, enabled=1, description=""):
    authorize()
    try:
        price, trial, grace = money(monthly_price), int(trial_days), int(grace_days)
    except (ValueError, TypeError) as exc:
        frappe.throw(str(exc))
    if not 0 <= trial <= 365 or not 0 <= grace <= 90:
        frappe.throw("Provide a non-negative price, trial of 0?365 days and grace of 0?90 days.")
    plan_name = str(plan_name).strip()
    if not plan_name or len(plan_name) > 80:
        frappe.throw("Plan name must contain 1?80 characters.")
    doc = frappe.get_doc("SaaS Plan", plan_name) if frappe.db.exists("SaaS Plan", plan_name) else frappe.new_doc("SaaS Plan")
    doc.update(dict(plan_name=plan_name, monthly_price=float(price), currency="BDT", trial_days=trial, grace_days=grace, enabled=int(enabled), description=description))
    doc.save(ignore_permissions=True)
    return doc.name


@frappe.whitelist(methods=["POST"])
def create_tenant(pharmacy_name, subdomain, owner_name, owner_email, company_abbr, plan, phone="", license_number=""):
    authorize()
    try:
        site = site_name(subdomain, frappe.conf.get("saas_tenant_domain", "localhost"))
    except ValueError as exc:
        frappe.throw(str(exc))
    if not re.fullmatch(r"[A-Z][A-Z0-9]{1,9}", company_abbr):
        frappe.throw("Company abbreviation must be 2?10 uppercase letters or digits.")
    validate_email_address(owner_email, throw=True)
    if owner_email.lower() in {"administrator", "guest"}:
        frappe.throw("Provide the owner's email address.")
    selected = frappe.get_doc("SaaS Plan", plan)
    if not selected.enabled:
        frappe.throw("Choose an enabled plan.")
    if not str(pharmacy_name).strip() or not str(owner_name).strip():
        frappe.throw("Pharmacy and owner names are required.")
    doc = frappe.get_doc(dict(doctype="Pharmacy Tenant", pharmacy_name=pharmacy_name.strip(), subdomain=subdomain,
        site_name=site, owner_name=owner_name.strip(), owner_email=owner_email.lower(), phone=phone,
        license_number=license_number, company_abbr=company_abbr, plan=plan, status="Pending",
        provision_token=secrets.token_urlsafe(32))).insert(ignore_permissions=True)
    _queue(doc, "provision")
    return doc.name


def _queue(doc, action):
    # Lock tenant row to serialize concurrent clicks and scheduler actions.
    frappe.db.sql("select name from `tabPharmacy Tenant` where name=%s for update", doc.name)
    if frappe.db.exists("SaaS Provisioning Job", {"tenant": doc.name, "status": ["in", ["Queued", "Running"]]}):
        frappe.throw("An operation is already pending for this pharmacy.")
    job = frappe.get_doc(dict(doctype="SaaS Provisioning Job", tenant=doc.name, action=action,
        status="Queued", requested_by=frappe.session.user)).insert(ignore_permissions=True)
    frappe.enqueue("pharmacy_bd.saas.worker.run", queue="long", timeout=3600,
        enqueue_after_commit=True, job_id="saas-" + job.name, record_name=job.name)
    return job.name


@frappe.whitelist(methods=["POST"])
def tenant_action(tenant, action):
    doc = tenant_doc(tenant)
    allowed = {"retry", "suspend", "reactivate", "invite", "backup"}
    if action not in allowed:
        frappe.throw("Unsupported action.")
    if doc.get("reporting_only") and action != "backup":
        frappe.throw("Enable tenant management first. A monitoring connection does not change pharmacy access.")
    if action == "retry":
        if doc.status not in {"Failed", "Pending"}:
            frappe.throw("Only failed or pending provisioning can be retried.")
        return _queue(doc, "provision")
    if doc.status not in {"Active", "Past Due", "Suspended"}:
        frappe.throw("Complete provisioning first.")
    if action == "reactivate" and (not doc.subscription_end or getdate(doc.subscription_end) < getdate(today())):
        frappe.throw("Record a renewal before reactivating an expired subscription.")
    return _queue(doc, action)


@frappe.whitelist(methods=["POST"])
def record_payment(tenant, reference, months=1, amount=None):
    doc = tenant_doc(tenant)
    if doc.get("reporting_only"):
        frappe.throw("Enable tenant management before recording subscription payments.")
    frappe.db.sql("select name from `tabPharmacy Tenant` where name=%s for update", doc.name)
    doc.reload()
    if doc.status not in {"Active", "Past Due", "Suspended"}:
        frappe.throw("Complete provisioning before recording a payment.")
    months = int(months)
    if not 1 <= months <= 36:
        frappe.throw("Months must be between 1 and 36.")
    plan = frappe.get_doc("SaaS Plan", doc.plan)
    try:
        expected = money(plan.monthly_price) * months
        received = money(amount)
    except (ValueError, TypeError) as exc:
        frappe.throw(str(exc))
    if expected <= 0 or received != expected:
        frappe.throw("Set a positive plan price and enter the exact payment amount for the selected months.")
    reference = str(reference).strip()
    if not reference or len(reference) > 140:
        frappe.throw("A unique payment reference is required (maximum 140 characters).")
    if frappe.db.exists("SaaS Payment", {"reference": reference}):
        frappe.throw("This payment reference has already been recorded.")
    base = max(getdate(doc.subscription_end or today()), getdate(today()))
    end = add_months(base, months)
    frappe.get_doc(dict(doctype="SaaS Payment", tenant=tenant, reference=reference, months=months,
        amount=float(expected), currency=plan.currency, paid_on=today(), period_end=end)).insert(ignore_permissions=True)
    doc.db_set("subscription_end", end)
    _queue(doc, "sync")
    return dict(subscription_end=end, amount=float(expected), currency=plan.currency)


@frappe.whitelist(methods=["POST"])
def change_plan(tenant, plan):
    doc = tenant_doc(tenant)
    if doc.get("reporting_only"):
        frappe.throw("Enable tenant management before changing the subscription plan.")
    frappe.db.sql("select name from `tabPharmacy Tenant` where name=%s for update", doc.name)
    doc.reload()
    if doc.status not in {"Active", "Past Due", "Suspended"}:
        frappe.throw("Complete provisioning before changing plans.")
    selected = frappe.get_doc("SaaS Plan", plan)
    if not selected.enabled:
        frappe.throw("Choose an enabled plan.")
    doc.plan = plan
    doc.save(ignore_permissions=True)
    _queue(doc, "sync")
    return doc.name


@frappe.whitelist()
def available_sites():
    """Discover local, unregistered pharmacy sites without returning configuration secrets."""
    authorize()
    from pathlib import Path
    from frappe.utils import get_bench_path
    from pharmacy_bd.saas.rules import site_name
    sites = (Path(get_bench_path()) / "sites").resolve()
    registered = set(frappe.get_all("Pharmacy Tenant", pluck="site_name"))
    domain = frappe.conf.get("saas_tenant_domain", "localhost")
    result = []
    for path in sites.iterdir():
        if not path.is_dir() or path.resolve().parent != sites or path.name in registered or path.name == frappe.local.site:
            continue
        suffix = "." + domain
        if not path.name.endswith(suffix) or not (path / "site_config.json").is_file():
            continue
        slug = path.name[:-len(suffix)]
        try:
            if site_name(slug, domain) == path.name:
                result.append(dict(site_name=path.name, subdomain=slug))
        except ValueError:
            continue
    return sorted(result, key=lambda r: r["site_name"])


@frappe.whitelist(methods=["POST"])
def connect_existing(site, pharmacy_name, owner_name, owner_email):
    """Attach an existing local pharmacy for reporting; never silently enable billing."""
    authorize()
    candidates = {row["site_name"]: row for row in available_sites()}
    if site not in candidates:
        frappe.throw("Select an available pharmacy site.")
    validate_email_address(owner_email, throw=True)
    if not str(pharmacy_name).strip() or not str(owner_name).strip():
        frappe.throw("Pharmacy and owner names are required.")
    from pharmacy_bd.saas.worker import read_config, write_config
    from pharmacy_bd.saas.reporting import connection, query
    from frappe.config import get_common_site_config
    config = {**get_common_site_config(), **read_config(site)}
    if config.get("saas_central") or config.get("saas_provision_token") or config.get("saas_managed"):
        frappe.throw("This site already has central management or an ownership claim. Ask your operator to reconcile it.")
    db_config = dict(host=config.get("db_host", "127.0.0.1"), port=int(config.get("db_port", 3306)),
                     user=config.get("db_user") or config["db_name"], password=config["db_password"],
                     database=config["db_name"], unix_socket=config.get("db_socket"))
    try:
        with connection(db_config) as db:
            # Both queries must succeed: this is an initialized ERPNext pharmacy, not an arbitrary database.
            companies = query(db, "SELECT name,abbr FROM `tabCompany` ORDER BY creation LIMIT 1")
            query(db, "SELECT name FROM `tabPOS Profile` LIMIT 1")
        if not companies:
            frappe.throw("Finish company setup on this pharmacy first.")
    except frappe.ValidationError:
        raise
    except Exception:
        frappe.throw("Could not connect to an initialized pharmacy on this site.")
    doc = frappe.get_doc(dict(doctype="Pharmacy Tenant", pharmacy_name=pharmacy_name.strip(),
        subdomain=candidates[site]["subdomain"], site_name=site, owner_name=owner_name.strip(), owner_email=owner_email,
        company_abbr=companies[0]["abbr"], plan="Starter", status="Active", reporting_only=1,
        provision_token=secrets.token_urlsafe(32), invitation_status="Pending")).insert(ignore_permissions=True)
    # The ownership marker alone does not alter login, subscription or POS behavior.
    write_config(site, dict(saas_provision_token=doc.provision_token))
    return doc.name


@frappe.whitelist(methods=["POST"])
def enable_management(tenant, plan):
    doc = tenant_doc(tenant)
    if not doc.get("reporting_only"):
        frappe.throw("Tenant management is already enabled.")
    selected = frappe.get_doc("SaaS Plan", plan)
    if not selected.enabled:
        frappe.throw("Choose an enabled plan.")
    from pharmacy_bd.saas.worker import assert_owned, write_config
    assert_owned(doc)
    frappe.db.sql("select name from `tabPharmacy Tenant` where name=%s for update", doc.name)
    doc.reload()
    if not doc.reporting_only:
        frappe.throw("Tenant management is already enabled.")
    doc.update(dict(reporting_only=0, plan=plan, subscription_end=add_days(today(), selected.trial_days)))
    doc.save(ignore_permissions=True)
    _queue(doc, "sync")
    write_config(doc.site_name, dict(saas_managed=1, saas_suspended=0,
        saas_subscription_end=str(doc.subscription_end), saas_grace_days=int(selected.grace_days)))
    return doc.name
