app_name = "pharmacy_bd"
app_title = "Pharmacy BD"
app_publisher = "Prescriptoo"
app_description = "Pharmacy rules for ERPNext + POS Awesome (Bangladesh)"
app_email = "dev@prescriptoo.invalid"
app_license = "proprietary"
required_apps = ["erpnext"]

after_install = ["pharmacy_bd.setup.custom_fields.make_custom_fields", "pharmacy_bd.branding.apply_branding", "pharmacy_bd.mvp_ui.apply_mvp_ui"]
after_migrate = ["pharmacy_bd.setup.custom_fields.make_custom_fields", "pharmacy_bd.branding.apply_branding", "pharmacy_bd.mvp_ui.apply_mvp_ui"]

# Prescriptoo branding (see pharmacy_bd/branding.py)
app_include_css = ["/assets/pharmacy_bd/css/branding.css"]
web_include_css = ["/assets/pharmacy_bd/css/branding.css"]

doc_events = {
	"POS Invoice": {"validate": "pharmacy_bd.mobile.validation.validate"},
	"Sales Invoice": {"validate": "pharmacy_bd.mobile.validation.validate"},
	"Batch": {"validate": "pharmacy_bd.batch.sync_pos_batch_price"},
	"User": {"before_insert": "pharmacy_bd.mvp_ui.default_module_profile"},
}

# Pharmacy rules are added during the trial (see docs/erpnext-pharmacy-pos-analysis.md, section 4):
# custom fields (fixtures), doc_events on POS Invoice / Sales Invoice / Purchase Receipt,
# the Controlled Drug Register, and the Bangla/English toggle.

# SaaS records exist only on sites explicitly configured as the central portal.
after_install.append("pharmacy_bd.saas.install.install")
after_migrate.append("pharmacy_bd.saas.install.install")
before_request = ["pharmacy_bd.saas.tenant.enforce_subscription"]
scheduler_events = {
    "hourly": ["pharmacy_bd.saas.worker.reconcile"],
    "daily_long": ["pharmacy_bd.saas.worker.backup_all"],
}
