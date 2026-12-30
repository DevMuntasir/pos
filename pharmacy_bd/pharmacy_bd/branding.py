"""Prescriptoo branding on top of Frappe / ERPNext, without editing either app.

What changes where:
  - Website Settings / Navbar Settings: app name, logo, splash, favicon, footer (this module).
  - UI strings: translations/en.csv overrides "ERPNext" / "Frappe" in English text
    (regenerate with `make_brand_translations` when Frappe or ERPNext is upgraded).
  - Desktop icon logos: public/css/branding.css (app_include_css in hooks.py).

Kept on purpose:
  - Names of other products (Frappe CRM, Frappe Cloud, Frappe HR, ...) are left as they are.
  - The "About" dialog and the "© Frappe Technologies" line stay: they carry the GPL licence
    notices for the open-source apps this system is built on.
"""

import csv
import os
import re

import frappe

BRAND = "Prescriptoo"
ICON = "/assets/pharmacy_bd/images/prescriptoo-icon.png"
LOGO = "/assets/pharmacy_bd/images/prescriptoo-logo.png"
FAVICON = "/assets/pharmacy_bd/images/prescriptoo-favicon.png"
POS_BRANDING = {
	"posa_enable_custom_branding": 1,
	"posa_brand_name": "Prescriptoo POS",
	"posa_brand_short_name": "Prescriptoo",
	"posa_brand_logo": ICON,
}
HIDDEN_HELP_ITEMS = {"Frappe Support"}

# Other Frappe products: their names are facts about a different product, not our branding.
_KEEP_AFTER_FRAPPE = r"(?:CRM|Cloud|HR|Mail|Helpdesk|School|UI|Insights|Technologies|Support|Drive|Builder|LMS|Books|Health|Desk)"
_FRAPPE_WORD = re.compile(rf"\bFrappe(?:\s+Framework)?\b(?!\s+{_KEEP_AFTER_FRAPPE}\b)(?!\.\w)")
_ERPNEXT_WORD = re.compile(r"\bERPNext\b")


def apply_branding():
	"""Idempotent. Runs after install and after every migrate."""
	ws = frappe.get_single("Website Settings")
	ws.update(
		{
			"app_name": BRAND,
			"app_logo": ICON,
			"splash_image": ICON,
			"favicon": FAVICON,
			"footer_powered": BRAND,
		}
	)
	ws.flags.ignore_mandatory = True
	ws.save(ignore_permissions=True)

	nav = frappe.get_single("Navbar Settings")
	nav.app_logo = ICON
	for item in nav.help_dropdown:
		if item.item_label in HIDDEN_HELP_ITEMS:
			item.hidden = 1
	nav.save(ignore_permissions=True)

	if frappe.get_meta("System Settings").has_field("app_name"):
		frappe.db.set_single_value("System Settings", "app_name", BRAND)

	# POS Awesome has its own brand fields on each POS Profile.
	if frappe.get_meta("POS Profile").has_field("posa_enable_custom_branding"):
		for name in frappe.get_all("POS Profile", pluck="name"):
			frappe.db.set_value("POS Profile", name, POS_BRANDING)

	frappe.clear_cache()


def rebrand(text: str) -> str:
	text = _ERPNEXT_WORD.sub(BRAND, text)
	return _FRAPPE_WORD.sub(BRAND, text)


def make_brand_translations(apps: str = "frappe,erpnext,posawesome") -> dict:
	"""Write translations/en.csv: every UI string of the given apps that names ERPNext or Frappe,
	mapped to the rebranded text. Run on the bench after upgrading Frappe/ERPNext:

	    bench --site <any site> execute pharmacy_bd.branding.make_brand_translations
	"""
	from babel.messages.pofile import read_po

	rows = {}
	for app in apps.split(","):
		pot = os.path.join(frappe.get_app_path(app.strip()), "locale", "main.pot")
		if not os.path.exists(pot):
			continue
		with open(pot, "rb") as fh:
			catalog = read_po(fh)
		for message in catalog:
			source = message.id
			if not source or not isinstance(source, str):
				continue
			if "©" in source:  # copyright / licence lines stay intact
				continue
			target = rebrand(source)
			if target != source:
				rows[(source, message.context or "")] = target

	path = os.path.join(frappe.get_app_path("pharmacy_bd"), "translations", "en.csv")
	os.makedirs(os.path.dirname(path), exist_ok=True)
	with open(path, "w", newline="", encoding="utf-8") as fh:
		writer = csv.writer(fh)
		for (source, context), target in sorted(rows.items()):
			writer.writerow([source, target, context] if context else [source, target])
	frappe.clear_cache()
	return {"strings": len(rows), "path": path}
