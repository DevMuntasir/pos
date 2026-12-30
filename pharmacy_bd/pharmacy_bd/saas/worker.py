"""Fixed-command provisioning worker. No shell interpolation or customer-supplied paths."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import frappe
from frappe.utils import add_days, get_bench_path, getdate, today
from pharmacy_bd.saas.rules import site_name, subscription_state


def command(args, timeout=1200):
    result = subprocess.run(["bench", *args], cwd=get_bench_path(), capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        # Do not persist command arguments, output or tracebacks: they can contain database credentials.
        raise RuntimeError("Bench operation failed. Review container logs and site state before retrying.")
    return result.stdout


def execute(site, method, values=None):
    return command(["--site", site, "execute", method, "--kwargs", json.dumps(values or {})])


def config_path(site):
    return Path(get_bench_path()) / "sites" / site / "site_config.json"


def read_config(site):
    return json.loads(config_path(site).read_text())


def write_config(site, values):
    path = config_path(site)
    conf = json.loads(path.read_text())
    conf.update(values)
    temp = path.with_suffix(".saas.tmp")
    temp.write_text(json.dumps(conf, indent=2))
    os.chmod(temp, 0o600)
    os.replace(temp, path)
    # The subscription request hook explicitly bypasses Frappe's config cache.


def progress(job, step):
    job.db_set("step", step)
    frappe.db.commit()


def assert_owned(doc):
    if read_config(doc.site_name).get("saas_provision_token") != doc.provision_token:
        raise RuntimeError("Site ownership check failed. No changes were made to that site.")


def provision(doc, job):
    site = doc.site_name
    sites = Path(get_bench_path()) / "sites"
    path = sites / site
    claim = sites / (".saas-claim-" + site)
    progress(job, "Checking site ownership")
    if not claim.exists():
        if path.exists():
            raise RuntimeError("Site already exists outside this tenant. Choose another subdomain.")
        with claim.open("x") as handle:
            handle.write(doc.provision_token)
        os.chmod(claim, 0o600)
    if claim.read_text() != doc.provision_token:
        raise RuntimeError("Site is reserved by another tenant.")
    if not config_path(site).exists():
        progress(job, "Creating isolated database and site")
        password = frappe.conf.get("saas_db_root_password") or os.environ.get("DB_ROOT_PASSWORD")
        if not password:
            # Local Docker trial only. Production uses a provisioning secret, never a portal field.
            from dotenv import dotenv_values
            password = dotenv_values(Path(get_bench_path()).parent / ".env").get("DB_ROOT_PASSWORD")
        if not password:
            raise RuntimeError("Configure the provisioning database credential before creating tenants.")
        command(["new-site", site, "--db-root-password", password, "--admin-password", secrets.token_urlsafe(36),
            "--mariadb-user-host-login-scope=%"], timeout=1800)
    conf = read_config(site)
    if conf.get("saas_provision_token") not in (None, doc.provision_token):
        raise RuntimeError("Site ownership check failed.")
    scheme = frappe.conf.get("saas_url_scheme", "https")
    port = frappe.conf.get("saas_public_port")
    host = f"{scheme}://{site}" + (f":{int(port)}" if port else "")
    write_config(site, dict(saas_provision_token=doc.provision_token, saas_managed=1,
        saas_suspended=1, host_name=host))
    for app in ("erpnext", "posawesome", "pharmacy_bd"):
        progress(job, "Installing " + app)
        installed = command(["--site", site, "list-apps"])
        if not any(line.split() and line.split()[0] == app for line in installed.splitlines()):
            command(["--site", site, "install-app", app], timeout=1800)
    progress(job, "Configuring company, stock and POS")
    execute(site, "pharmacy_bd.setup.site.complete_setup", dict(company_name=doc.pharmacy_name, company_abbr=doc.company_abbr))
    execute(site, "pharmacy_bd.setup.pharmacy.configure", dict(company=doc.pharmacy_name))
    execute(site, "pharmacy_bd.saas.tenant.setup_owner", dict(email=doc.owner_email, owner_name=doc.owner_name, company=doc.pharmacy_name))
    plan = frappe.get_doc("SaaS Plan", doc.plan)
    if not doc.subscription_end:
        doc.db_set("subscription_end", add_days(today(), plan.trial_days))
    doc.db_set("manual_suspension", 0)
    sync(doc)
    # Invitation failures are retryable separately; they must not hide an otherwise active tenant.
    progress(job, "Site ready; sending owner invitation")
    invite(doc)


def invite(doc):
    try:
        execute(doc.site_name, "pharmacy_bd.saas.tenant.invite_owner", dict(email=doc.owner_email))
    except Exception:
        message = "Owner invitation could not be sent. Configure outgoing email, then use Invite owner."
        doc.db_set({"invitation_status": "Failed", "invitation_error": message})
        frappe.db.commit()
        raise RuntimeError(message) from None
    doc.db_set({"invitation_status": "Queued", "invitation_error": ""})


def sync(doc):
    assert_owned(doc)
    if doc.get("reporting_only"):
        return
    plan = frappe.get_doc("SaaS Plan", doc.plan)
    state = "Suspended" if doc.manual_suspension else subscription_state(getdate(doc.subscription_end), plan.grace_days, getdate(today()))
    write_config(doc.site_name, dict(saas_suspended=int(state == "Suspended"),
        saas_subscription_end=str(doc.subscription_end), saas_grace_days=int(plan.grace_days)))
    doc.db_set("status", state)
    if state == "Suspended":
        execute(doc.site_name, "pharmacy_bd.saas.tenant.revoke_sessions")


def run(record_name):
    if not frappe.conf.get("saas_central"):
        raise RuntimeError("Central site required")
    job = frappe.get_doc("SaaS Provisioning Job", record_name)
    if job.status != "Queued":
        return
    doc = frappe.get_doc("Pharmacy Tenant", job.tenant)
    # Whitelisted API validation is repeated at the process boundary.
    job.db_set("status", "Running")
    frappe.db.commit()
    try:
        if site_name(doc.subdomain, frappe.conf.get("saas_tenant_domain", "localhost")) != doc.site_name:
            raise RuntimeError("Tenant hostname does not match the configured domain")
        if job.action == "provision":
            doc.db_set("status", "Provisioning")
            provision(doc, job)
        else:
            assert_owned(doc)
            progress(job, job.action.title())
            if job.action == "suspend":
                doc.db_set("manual_suspension", 1)
                sync(doc)
            elif job.action == "reactivate":
                if getdate(doc.subscription_end) < getdate(today()):
                    raise RuntimeError("Subscription has expired. Record a renewal first.")
                doc.db_set("manual_suspension", 0)
                sync(doc)
            elif job.action == "sync":
                sync(doc)
            elif job.action == "invite":
                invite(doc)
            elif job.action == "backup":
                command(["--site", doc.site_name, "backup", "--with-files"], timeout=1800)
            else:
                raise RuntimeError("Unknown provisioning operation")
        job.db_set({"status": "Completed", "step": "Completed", "error": ""})
        doc.db_set("last_error", "")
        frappe.db.commit()
    except Exception as exc:
        frappe.db.rollback()
        # Only our explicit operational errors are safe to display.
        message = str(exc) if type(exc) is RuntimeError else "Operation failed. Check site configuration and retry; contact your operator if it persists."
        job.db_set({"status": "Failed", "error": message})
        doc.reload()
        if doc.status == "Provisioning":
            doc.db_set("status", "Failed")
        doc.db_set("last_error", message)
        frappe.db.commit()


def reconcile():
    """Hourly central task; request-time checks enforce expiry even if this task is delayed."""
    if not frappe.conf.get("saas_central"):
        return
    from pharmacy_bd.saas.api import _queue
    for name in frappe.get_all("Pharmacy Tenant", filters={"status": ["in", ["Active", "Past Due", "Suspended"]]}, pluck="name"):
        if not frappe.db.exists("SaaS Provisioning Job", {"tenant": name, "status": ["in", ["Queued", "Running"]]}):
            _queue(frappe.get_doc("Pharmacy Tenant", name), "sync")
    frappe.db.commit()


def backup_all():
    """Daily backups, retained locally; off-site replication is an operator responsibility."""
    if not frappe.conf.get("saas_central"):
        return
    from pharmacy_bd.saas.api import _queue
    for name in frappe.get_all("Pharmacy Tenant", filters={"status": ["in", ["Active", "Past Due", "Suspended"]]}, pluck="name"):
        if not frappe.db.exists("SaaS Provisioning Job", {"tenant": name, "status": ["in", ["Queued", "Running"]]}):
            _queue(frappe.get_doc("Pharmacy Tenant", name), "backup")
    frappe.db.commit()
