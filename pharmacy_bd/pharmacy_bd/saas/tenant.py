"""Tenant-side operations invoked only by the trusted provisioning worker, never HTTP."""
import frappe
from frappe.utils import getdate, today
from pharmacy_bd.saas.rules import subscription_state


def setup_owner(email, owner_name, company):
    if not frappe.conf.get("saas_managed"):
        frappe.throw("Managed pharmacy required")
    if not frappe.db.exists("User", email):
        frappe.get_doc(dict(doctype="User", email=email, first_name=owner_name,
            enabled=1, send_welcome_email=0, user_type="System User",
            roles=[dict(role="System Manager")])).insert(ignore_permissions=True)
    frappe.db.set_single_value("Website Settings", "disable_signup", 1)
    user = frappe.get_doc("User", email)
    user.add_roles("System Manager", "Sales Manager", "Stock Manager", "Accounts Manager", "POS Awesome Supervisor")
    from pharmacy_bd.setup.pharmacy import create_pos_profile
    create_pos_profile(company, [email, "Administrator"])
    frappe.db.commit()


def invite_owner(email):
    if not frappe.conf.get("saas_managed"):
        frappe.throw("Managed pharmacy required")
    if not frappe.db.exists("Email Account", {"default_outgoing": 1, "enable_outgoing": 1}):
        # Can inherit the bench SMTP settings without copying account secrets into every database.
        if not frappe.conf.get("mail_server"):
            raise RuntimeError("Site is ready. Configure outgoing email, then use Invite Owner.")
    frappe.get_doc("User", email)._reset_password(send_email=True)
    frappe.db.commit()


def revoke_sessions():
    from frappe.sessions import clear_sessions
    for user in frappe.get_all("User", filters={"enabled": 1}, pluck="name"):
        if user != "Guest":
            clear_sessions(user=user, force=True)
    frappe.db.commit()


def enforce_subscription():
    # Frappe caches request configuration for 60 seconds. Access changes must
    # take effect on the next request, including requests with existing sessions.
    from frappe.config import get_site_config

    config = get_site_config(cached=False)
    if not config.get("saas_managed"):
        return
    suspended = config.get("saas_suspended")
    end = config.get("saas_subscription_end")
    if end and subscription_state(getdate(end), config.get("saas_grace_days", 0), getdate(today())) == "Suspended":
        suspended = True
    if suspended:
        frappe.throw("This pharmacy subscription is suspended. Contact your service provider for renewal or data export.", frappe.PermissionError)
