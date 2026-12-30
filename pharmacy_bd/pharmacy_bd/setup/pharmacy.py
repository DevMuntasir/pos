"""Configure a pharmacy site after the setup wizard. Idempotent: safe to run again.

    bench --site pharmacy-a.localhost execute pharmacy_bd.setup.pharmacy.configure \
        --kwargs '{"company": "Pharmacy A"}'

Users (cashier / pharmacist) are created separately by `create_staff`, so passwords and PINs
never live in code.
"""

import frappe
from frappe.utils.password import update_password

from pharmacy_bd.setup.custom_fields import make_custom_fields

UOMS = {"Pcs": 1, "Strip": 1, "Box": 1, "Bottle": 1, "Tube": 1}  # name -> must_be_whole_number
ITEM_GROUPS = ["Tablet & Capsule", "Liquid", "Injection", "Topical", "Other Medicine"]
PRICE_LIST = "MRP"
WALK_IN = "Walk-in Customer"
PHARMACIST_ROLE = "Pharmacist"
POS_PROFILE_SUFFIX = "Counter 1"
DIGITAL_PAYMENTS = [  # (mode of payment, type, account name)
	("bKash", "Phone", "bKash"),
	("Nagad", "Phone", "Nagad"),
	("Card", "Bank", "Card Settlement"),
]


def configure(company: str) -> dict:
	abbr = frappe.db.get_value("Company", company, "abbr")
	if not abbr:
		frappe.throw(f"Company {company} not found; run pharmacy_bd.setup.site.complete_setup first")

	make_custom_fields()
	_uoms()  # before stock settings, which default to Pcs
	_stock_settings()
	warehouses = _warehouses(company, abbr)
	_item_groups()
	_roles()
	_price_list()
	_walk_in_customer()
	payments = _payment_modes(company, abbr)
	frappe.db.commit()
	return {"warehouses": warehouses, "payments": payments}


def _stock_settings():
	ss = frappe.get_single("Stock Settings")
	ss.update(
		{
			"enable_serial_and_batch_no_for_item": 1,
			"use_serial_batch_fields": 1,  # batch_no can be set directly on rows
			"auto_create_serial_and_batch_bundle_for_outward": 1,
			"pick_serial_and_batch_based_on": "Expiry",  # FEFO
			"allow_negative_stock": 0,
			"allow_negative_stock_for_batch": 0,
			"stock_uom": "Pcs",
		}
	)
	ss.save()


def _warehouses(company: str, abbr: str) -> dict:
	"""Sellable is the only warehouse a POS Profile uses; quarantine/damaged stock can never be sold."""
	parent = f"All Warehouses - {abbr}"
	names = {}
	for key, label in (("sellable", "Sellable"), ("quarantine", "Quarantine"), ("damaged", "Damaged & Expired")):
		name = f"{label} - {abbr}"
		if not frappe.db.exists("Warehouse", name):
			frappe.get_doc(
				{"doctype": "Warehouse", "warehouse_name": label, "company": company, "parent_warehouse": parent}
			).insert()
		names[key] = name
	# Sending customer returns to Quarantine is a server hook (next spike step), not a setting.
	return names


def _uoms():
	for name, whole in UOMS.items():
		if not frappe.db.exists("UOM", name):
			frappe.get_doc({"doctype": "UOM", "uom_name": name, "must_be_whole_number": whole}).insert()


def _item_groups():
	if not frappe.db.exists("Item Group", "Medicines"):
		frappe.get_doc({"doctype": "Item Group", "item_group_name": "Medicines", "parent_item_group": "All Item Groups", "is_group": 1}).insert()
	for g in ITEM_GROUPS:
		if not frappe.db.exists("Item Group", g):
			frappe.get_doc({"doctype": "Item Group", "item_group_name": g, "parent_item_group": "Medicines"}).insert()


def _roles():
	if not frappe.db.exists("Role", PHARMACIST_ROLE):
		frappe.get_doc({"doctype": "Role", "role_name": PHARMACIST_ROLE, "desk_access": 1}).insert()


def _price_list():
	if not frappe.db.exists("Price List", PRICE_LIST):
		frappe.get_doc(
			{"doctype": "Price List", "price_list_name": PRICE_LIST, "currency": "BDT", "selling": 1, "enabled": 1}
		).insert()
	frappe.db.set_single_value("Selling Settings", "selling_price_list", PRICE_LIST)


def _walk_in_customer():
	if not frappe.db.exists("Customer", WALK_IN):
		frappe.get_doc(
			{
				"doctype": "Customer",
				"customer_name": WALK_IN,
				"customer_type": "Individual",
				"customer_group": "Individual",
				"territory": "Bangladesh",
			}
		).insert()


def _payment_modes(company: str, abbr: str) -> list[str]:
	modes = [("Cash", f"Cash - {abbr}")]
	for mop, mop_type, account_label in DIGITAL_PAYMENTS:
		account = f"{account_label} - {abbr}"
		if not frappe.db.exists("Account", account):
			frappe.get_doc(
				{
					"doctype": "Account",
					"account_name": account_label,
					"company": company,
					"parent_account": f"Bank Accounts - {abbr}",
					"account_type": "Bank",
				}
			).insert()
		if not frappe.db.exists("Mode of Payment", mop):
			frappe.get_doc({"doctype": "Mode of Payment", "mode_of_payment": mop, "type": mop_type, "enabled": 1}).insert()
		modes.append((mop, account))

	for mop, account in modes:
		doc = frappe.get_doc("Mode of Payment", mop)
		if not any(a.company == company for a in doc.accounts):
			doc.append("accounts", {"company": company, "default_account": account})
			doc.save()
	return [m for m, _ in modes]


def create_pos_profile(company: str, users: list[str]) -> str:
	"""One counter. Offline settings follow the decisions in docs/erpnext-pharmacy-pos-analysis.md §6."""
	abbr = frappe.db.get_value("Company", company, "abbr")
	name = f"{POS_PROFILE_SUFFIX} - {abbr}"
	doc = frappe.get_doc("POS Profile", name) if frappe.db.exists("POS Profile", name) else frappe.new_doc("POS Profile")
	doc.update(
		{
			"__newname": name,
			"company": company,
			"warehouse": f"Sellable - {abbr}",
			"customer": WALK_IN,
			"selling_price_list": PRICE_LIST,
			"currency": "BDT",
			"write_off_account": f"Write Off - {abbr}",
			"write_off_cost_center": f"Main - {abbr}",
			"write_off_limit": 1,  # rounding to the taka
			"cost_center": f"Main - {abbr}",
			"allow_rate_change": 0,  # never above/below MRP at the counter
			"allow_discount_change": 1,
			"allow_partial_payment": 1,  # credit (due) sales
			"validate_stock_on_save": 1,
			"hide_images": 1,
			# POS Awesome
			"posa_auto_set_batch": 1,
			"posa_search_batch_no": 1,
			"posa_local_storage": 1,
			"posa_offline_cashier_access_hours": 168,  # decided: 7 days offline
			"posa_offline_cache_max_age_hours": 168,
			"posa_display_items_in_stock": 1,
			"posa_enable_custom_branding": 1,
			"posa_brand_name": "Prescriptoo POS",
			"posa_brand_short_name": "Prescriptoo",
			"posa_brand_logo": "/assets/pharmacy_bd/images/prescriptoo-icon.png",
		}
	)
	doc.set("payments", [])
	for i, mop in enumerate(["Cash", "bKash", "Nagad", "Card"]):
		doc.append("payments", {"mode_of_payment": mop, "default": 1 if i == 0 else 0})
	doc.set("applicable_for_users", [])
	for i, user in enumerate(users):
		doc.append("applicable_for_users", {"user": user, "default": 1 if i == 0 else 0})
	doc.set("item_groups", [])
	doc.append("item_groups", {"item_group": "Medicines"})
	doc.save() if not doc.is_new() else doc.insert()
	frappe.db.commit()
	return doc.name


def create_staff(email: str, first_name: str, password: str, pos_pin: str, pharmacist: int = 0) -> str:
	"""Create or update a counter user. Pharmacists can verify prescriptions (rx_verified_by)."""
	roles = ["Sales User", "Stock User", "Accounts User"]
	if int(pharmacist):
		roles += [PHARMACIST_ROLE, "POS Awesome Supervisor"]
	if frappe.db.exists("User", email):
		user = frappe.get_doc("User", email)
	else:
		user = frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": first_name, "send_welcome_email": 0, "user_type": "System User"}
		).insert()
	existing = {r.role for r in user.roles}
	user.add_roles(*[r for r in roles if r not in existing])
	user.posa_pos_pin = pos_pin
	user.save()
	if not int(pharmacist):
		from pharmacy_bd.mvp_ui import set_cashier

		set_cashier(email)
	update_password(email, password)
	frappe.db.commit()
	return email
