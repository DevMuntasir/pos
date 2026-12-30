"""Hide everything from the desk that the pharmacy MVP does not use.

How: Frappe v16 builds each user's navigation (app rail, sidebars, workspaces, module pages)
from the user's blocked modules, and a Module Profile sets those for a group of users.

  - "Prescriptoo Admin": Administrator and System Managers. Non-MVP modules hidden, the
    system tools (Build, System, Email, ...) kept.
  - "Prescriptoo Pharmacy": owner / pharmacist. Keeps selling, stock, buying, accounts, the POS,
    users, printing, data import and company setup.
  - "Prescriptoo Cashier": also hides buying, accounting and admin tools. Cashiers land on
    the POS workspace.

This hides navigation only. Document access still comes from roles and permissions, so a
hidden module never breaks a link field or a report that points into it. To bring a module
back, remove it from the lists below and run `bench migrate` (or `apply_mvp_ui`).
"""

import frappe

ADMIN_PROFILE = "Prescriptoo Admin"
PHARMACY_PROFILE = "Prescriptoo Pharmacy"
CASHIER_PROFILE = "Prescriptoo Cashier"
CASHIER_WORKSPACE = "POS Awesome"

# Not in the MVP: production, projects, sales pipeline, fixed assets, service desk, websites,
# integrations and other tooling a single pharmacy does not need.
NON_MVP_MODULES = [
	# ERPNext
	"Assets",
	"Bulk Transaction",
	"Communication",
	"CRM",
	"EDI",
	"ERPNext Integrations",
	"Maintenance",
	"Manufacturing",
	"Portal",
	"Projects",
	"Quality Management",
	"Regional",
	"Subcontracting",
	"Support",
	"Telephony",
	"Utilities",
	# Frappe
	"Automation",
	"Flow",
	"Geo",
	"Integrations",
	"Studio",
	"Website",
	"Workflow",
]

# System tools: for the system admin, not the pharmacy.
PHARMACY_EXTRA_MODULES = ["Build", "Contacts", "Email", "System"]

# A cashier sells from the POS; buying, accounting and setup belong to the pharmacist/owner.
CASHIER_EXTRA_MODULES = [
	"Accounts",
	"Buying",
	"Build",
	"Contacts",
	"Core",
	"Custom",
	"Data",
	"Email",
	"Printing",
	"Setup",
	"System",
	"Users",
]

HIDDEN_SETTINGS_ITEMS = {"Delete Demo Data"}

# Entries hidden inside the sidebars that stay, matched on what they open (DocType, Report,
# Page or URL), in every sidebar they appear in.
HIDDEN_SIDEBAR_LINKS = {
	# Selling: sales go through Prescriptoo POS as Sales Invoices
	"Quotation", "Sales Order", "Delivery Note", "point-of-sale", "POS Invoice", "POS Settings",
	"Territory", "Sales Person",
	# Buying: no tendering
	"Request for Quotation", "Supplier Quotation", "Supplier Quotation Comparison",
	"Supplier Scorecard",
	# Accounts: no banking integration, budgets, withholding tax, multi-currency, dimensions
	"/banking", "Bank Clearance", "Bank Account",
	"Budget", "Cost Center Allocation", "Monthly Distribution", "Budget Variance Report",
	"Item Tax Template", "Tax Rule", "Tax Withholding Category",
	"Trial Balance for Party", "Consolidated Financial Statement", "Profitability Analysis",
	"Accounting Dimension", "Account Category", "Financial Report Template",
	"Payment Terms Template", "Currency Exchange", "Currency Exchange Settings",
	"Subscription Settings",
	# Stock: no serial numbers, variants, picking, inspection, landed cost
	"Pick List", "Landed Cost Voucher", "Quality Inspection", "Packing Slip",
	"Serial No", "Serial and Batch Bundle", "Item Attribute", "Inventory Dimension",
	"Item Variant Settings", "Delivery Settings", "Stock Reposting Settings", "Stock Projected Qty",
	# Setup: no HR structure, telephony or other integrations
	"Branch", "Department", "Designation", "Holiday List", "Authorization Rule", "Email Digest",
	"Rename Tool", "Bulk Transaction Log", "Transaction Deletion Record",
	"Incoming Call Settings", "Voice Call Settings", "Call Log", "Telephony Call Type",
	"Communication Medium", "Code List", "Common Code",
}
# Links dropped from the report/setup cards on workspace home pages, on top of the list above
# and of anything that lives in a hidden module.
HIDDEN_CARD_LINKS = HIDDEN_SIDEBAR_LINKS | {
	# Selling
	"Sales Order Analysis", "Sales Order Trends", "Quotation Trends", "Territory-wise Sales", "Lost Quotations",
	"Payment Terms Status for Sales Order", "Promotional Scheme", "Coupon Code", "Product Bundle",
	"Loyalty Program", "Shipping Rule", "Sales Partner", "Terms and Conditions",
	# Stock
	"Reserved Stock", "Product Bundle Balance", "warehouse-capacity-summary", "Serial No Status",
	"Serial No Ledger", "Serial No Warranty Expiry", "Serial No Service Contract Expiry",
	"Available Serial No", "Delivery Note Trends", "Requested Items To Be Transferred",
	"Delayed Item Report", "Delayed Order Report", "Landed Cost Report", "Item Variant Details",
	"Item Where Used", "UOM Category", "Warehouse Type", "Customs Tariff Number",
	"Quality Inspection Template", "Quality Inspection Parameter", "Shipment Parcel Template",
	# Buying
	"Procurement Tracker", "Item Wise Consumption", "Supplier Scorecard Criteria",
	"Supplier Scorecard Variable", "Supplier Scorecard Standing",
	# Accounting
	"Consolidated Trial Balance", "Custom Financial Statement", "Payment Period Based On Invoice Date",
	"Deferred Revenue and Expense", "Chart of Accounts Importer", "Exchange Rate Revaluation",
	"Process Deferred Accounting", "Finance Book", "Tax Withholding Group", "Dunning Type",
	"Cheque Print Template",
}
# Section headings left empty by the list above.
HIDDEN_SIDEBAR_SECTIONS = {
	"Accounts": {"Banking", "Budgeting"},
	"Stock": {"Tools"},
	"Setup": {"Organization", "Integrations"},
}

# Blocks dropped from workspace home pages, by the widget they show. Onboarding blocks go
# everywhere. Everything not listed stays.
HIDDEN_WORKSPACE_BLOCKS = {
	"Home": {"Bank Balance", "Orders to Deliver", "Orders to Bill", "Open ToDos", "Users", "Error Logs",
		"Failed Scheduled Jobs"},
	"Selling": {"Sales Order Analysis", "Sales Orders to Deliver", "Sales Orders to Bill",
		"Sales Team Reports", "Point of Sale"},
	"Stock": {"Tools", "Audit Reports"},
	"Buying": {"Subcontracting Reports"},
	"Accounting": {"Tax & Compliance", "Banking", "Reconciliation", "Ledger Tools", "Share Management",
		"Invoicing & Payments"},
	"Payments": {"Bank Balance"},
	"Financial Reports": {"Budget Variance"},
	"POS Awesome": {"Delivery Charges", "Gift Cards", "Item Exchange", "Offers &amp; Coupons",
		"Offers & Coupons"},
}
WORKSPACE_TEXT = {"POS Awesome": {"POS Awesome": "Prescriptoo POS"}}


def apply_mvp_ui():
	"""Idempotent. Runs after install and after every migrate."""
	existing = set(frappe.get_all("Module Def", pluck="name"))
	admin = [m for m in NON_MVP_MODULES if m in existing]
	pharmacy = admin + [m for m in PHARMACY_EXTRA_MODULES if m in existing]
	cashier = pharmacy + [m for m in CASHIER_EXTRA_MODULES if m in existing and m not in pharmacy]

	_module_profile(ADMIN_PROFILE, admin)
	_module_profile(PHARMACY_PROFILE, pharmacy)
	_module_profile(CASHIER_PROFILE, cashier)

	for user in frappe.get_all("User", filters={"user_type": "System User"}, fields=["name", "module_profile"]):
		if user.name == "Administrator" or "System Manager" in frappe.get_roles(user.name):
			if user.module_profile != ADMIN_PROFILE:
				_set_profile(user.name, ADMIN_PROFILE)
		elif not user.module_profile:
			_set_profile(user.name, PHARMACY_PROFILE)

	for sidebar in frappe.get_all("Sidebar", pluck="name"):
		_hide_sidebar_items(sidebar)

	for workspace in HIDDEN_WORKSPACE_BLOCKS:
		if frappe.db.exists("Workspace", workspace):
			_trim_workspace(workspace)

	# the "make your first sale" style checklists on workspaces
	frappe.db.set_single_value("System Settings", "enable_onboarding", 0)

	nav = frappe.get_single("Navbar Settings")
	for item in nav.settings_dropdown:
		if item.item_label in HIDDEN_SETTINGS_ITEMS:
			item.hidden = 1
	nav.save(ignore_permissions=True)

	frappe.clear_cache()


def set_cashier(user: str):
	"""Cashier navigation: the cashier profile, landing on the POS workspace."""
	_set_profile(user, CASHIER_PROFILE)
	if frappe.db.exists("Workspace", CASHIER_WORKSPACE):
		frappe.db.set_value("User", user, "default_workspace", CASHIER_WORKSPACE)


def default_module_profile(doc, method=None):
	"""User before_insert: new desk users start with the pharmacy profile."""
	if doc.user_type in (None, "", "System User") and not doc.module_profile:
		if frappe.db.exists("Module Profile", PHARMACY_PROFILE):
			doc.module_profile = PHARMACY_PROFILE


def _module_profile(name: str, modules: list[str]):
	if frappe.db.exists("Module Profile", name):
		doc = frappe.get_doc("Module Profile", name)
		if [d.module for d in doc.block_modules] == modules:
			return
	else:
		doc = frappe.new_doc("Module Profile")
		doc.module_profile_name = name
	doc.set("block_modules", [{"module": m} for m in modules])
	# on_update pushes the new list to every user who already has this profile
	doc.save(ignore_permissions=True)


def _set_profile(user: str, profile: str):
	doc = frappe.get_doc("User", user)
	doc.module_profile = profile  # User.validate copies the profile's blocked modules
	doc.flags.ignore_permissions = True
	doc.save(ignore_permissions=True)


def _hide_sidebar_items(sidebar: str):
	"""Mark entries hidden in the site's layer of a sidebar (what "Edit sidebar → for everyone"
	saves), so the app's own sidebar stays untouched and upgrades keep working."""
	from frappe.desk.doctype.custom_sidebar.custom_sidebar import get_sidebar_layer, save_site_sidebar

	state = get_sidebar_layer("site", sidebar=sidebar)
	sections = HIDDEN_SIDEBAR_SECTIONS.get(sidebar, set())
	changed = False
	for item in state["items"]:
		is_section = item.get("type") == "Section Break"
		target = item.get("link_to") or item.get("url")
		hide = (is_section and item.get("label") in sections) or (not is_section and target in HIDDEN_SIDEBAR_LINKS)
		if hide and not item.get("hidden"):
			item["hidden"] = 1
			changed = True
	if changed:
		save_site_sidebar(sidebar=sidebar, items=state["items"], modified=state["modified"])


def _trim_workspace(workspace: str):
	"""Save the site's layout of a standard workspace: the app's own layout minus non-MVP blocks.
	Built from the app's base every time, so upgrades to the base still come through. A workspace
	an app created as site data (not standard, e.g. POS Awesome's) is filtered in place."""
	import json

	from frappe.desk.doctype.custom_workspace.custom_workspace import upsert_content_customization

	base = json.loads(frappe.db.get_value("Workspace", workspace, "content") or "[]")
	standard = frappe.db.get_value("Workspace", workspace, "standard")
	drop = HIDDEN_WORKSPACE_BLOCKS.get(workspace, set())
	texts = WORKSPACE_TEXT.get(workspace, {})
	cards = _card_links(workspace) if standard else {}
	blocks, new_cards = [], []
	for block in base:
		data = block.get("data") or {}
		if block.get("type") == "onboarding":
			continue
		if data.get(f"{block.get('type')}_name") in drop:
			continue
		if block.get("type") == "card" and data.get("card_name") in cards:
			links = cards[data["card_name"]]
			kept = [link for link in links if not _hidden_link(link)]
			if not kept:
				continue
			if len(kept) != len(links):
				# a card with the same label replaces the app's card (build_links_table_from_card)
				new_cards.append({"label": data["card_name"], "links": json.dumps(kept), "link_count": len(kept)})
		for old, new in texts.items():
			if old in (data.get("text") or ""):
				data["text"] = data["text"].replace(old, new)
		blocks.append(block)
	if standard:
		_reset_widgets(workspace)
		upsert_content_customization(workspace, blocks, {"card": new_cards} if new_cards else {})
	elif blocks != base:
		frappe.db.set_value("Workspace", workspace, "content", json.dumps(blocks))


def _card_links(workspace: str) -> dict[str, list[dict]]:
	"""The app's cards of a workspace: label -> its links."""
	cards, current = {}, None
	for row in frappe.get_all(
		"Workspace Link",
		filters={"parent": workspace, "parenttype": "Workspace"},
		fields=["type", "label", "link_type", "link_to", "onboard", "only_for", "dependencies",
			"is_query_report", "description"],
		order_by="idx",
	):
		if row.type == "Card Break":
			current = cards.setdefault(row.label, [])
		elif current is not None:
			current.append({k: v for k, v in row.items() if k != "type" and v not in (None, "")})
	return cards


def _hidden_link(link: dict) -> bool:
	if link.get("link_to") in HIDDEN_CARD_LINKS:
		return True
	link_type = link.get("link_type")
	if link_type in ("DocType", "Report", "Page") and link.get("link_to"):
		module = frappe.db.get_value(link_type, link["link_to"], "module", cache=True)
		return module in NON_MVP_MODULES
	return False


def _reset_widgets(workspace: str):
	"""Forget card widgets saved by an earlier run, so each run starts from the app's cards."""
	if frappe.db.exists("Custom Workspace", workspace):
		frappe.db.set_value("Custom Workspace", workspace, "widgets", "{}")
