"""Central-only records. Installed by an explicit site configuration flag."""
import frappe

def field(name, kind="Data", **kw):
    return dict(fieldname=name, label=name.replace("_", " ").title(), fieldtype=kind, **kw)

def install():
    if not frappe.conf.get("saas_central"):
        return
    definitions = {
        "SaaS Plan": [field("plan_name", reqd=1, unique=1), field("enabled", "Check", default="1"),
            field("monthly_price", "Currency", reqd=1), field("currency", default="BDT", reqd=1),
            field("trial_days", "Int", default="14"), field("grace_days", "Int", default="7"),
            field("description", "Small Text")],
        "Pharmacy Tenant": [field("pharmacy_name", reqd=1), field("subdomain", reqd=1, unique=1),
            field("site_name", read_only=1, unique=1), field("owner_name", reqd=1),
            field("owner_email", options="Email", reqd=1), field("phone"), field("license_number"),
            field("company_abbr", reqd=1), field("plan", "Link", options="SaaS Plan", reqd=1),
            field("status", "Select", options="Pending\nProvisioning\nActive\nPast Due\nSuspended\nFailed", default="Pending", read_only=1),
            field("subscription_end", "Date", read_only=1), field("manual_suspension", "Check", read_only=1),
            field("reporting_only", "Check", default="0", read_only=1),
            field("provision_token", "Data", hidden=1, read_only=1), field("last_error", "Small Text", read_only=1),
            field("invitation_status", "Select", options="Pending\nQueued\nFailed", default="Pending", read_only=1),
            field("invitation_error", "Small Text", read_only=1)],
        "SaaS Payment": [field("tenant", "Link", options="Pharmacy Tenant", reqd=1),
            field("reference", reqd=1, unique=1), field("amount", "Currency", reqd=1),
            field("currency", reqd=1), field("months", "Int", reqd=1), field("paid_on", "Date", reqd=1),
            field("period_end", "Date", read_only=1)],
        "SaaS Provisioning Job": [field("tenant", "Link", options="Pharmacy Tenant", reqd=1),
            field("action", reqd=1), field("status", "Select", options="Queued\nRunning\nCompleted\nFailed", default="Queued"),
            field("step"), field("error", "Small Text"), field("requested_by", "Link", options="User")],
    }
    for name, fields in definitions.items():
        if frappe.db.exists("DocType", name):
            doc = frappe.get_doc("DocType", name)
            existing = {f.fieldname for f in doc.fields}
            missing = [f for f in fields if f["fieldname"] not in existing]
            if missing:
                for definition in missing:
                    doc.append("fields", definition)
                doc.save(ignore_permissions=True)
            continue
        frappe.get_doc(dict(doctype="DocType", name=name, module="Pharmacy BD", custom=1,
            autoname="field:plan_name" if name == "SaaS Plan" else "hash", track_changes=1,
            fields=fields, permissions=[dict(role="System Manager", read=1, report=1, export=1)] )).insert(ignore_permissions=True)
    if not frappe.db.exists("SaaS Plan", "Starter"):
        frappe.get_doc(dict(doctype="SaaS Plan", plan_name="Starter", monthly_price=0,
            currency="BDT", trial_days=14, grace_days=7,
            description="Set your selling price before recording subscriptions.")).insert(ignore_permissions=True)
    frappe.db.commit()
