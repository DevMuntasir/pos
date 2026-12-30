import frappe
from pharmacy_bd.saas.api import authorize

no_cache = True

def get_context(context):
    if frappe.session.user == "Guest":
        frappe.local.flags.redirect_location = "/login?redirect-to=/saas"
        raise frappe.Redirect
    authorize()
    context.no_cache = 1
    context.title = "Prescriptoo Superadmin"
    context.csrf_token = frappe.sessions.get_csrf_token()
    context.saas_scheme = frappe.conf.get("saas_url_scheme", "https")
    context.saas_port = frappe.conf.get("saas_public_port") or ""
