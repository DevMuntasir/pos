"""Import medicines (from the MedEx sample JSON) and load trial opening stock.

    bench --site pharmacy-a.localhost execute pharmacy_bd.setup.catalog.import_items \
        --kwargs '{"path": "/workspace/trial/data/medex-sample.json"}'
    bench --site pharmacy-a.localhost execute pharmacy_bd.setup.catalog.load_trial_opening_stock \
        --kwargs '{"company": "Pharmacy A"}'

In production the catalog comes from the central site; this file loader is for the trial.
"""

import json

import frappe
from frappe.utils import add_days, flt, today

from pharmacy_bd.setup.pharmacy import PRICE_LIST

FORM_GROUPS = [  # (substring of MedEx dosage form, item group)
	("tablet", "Tablet & Capsule"),
	("capsule", "Tablet & Capsule"),
	("injection", "Injection"),
	("syrup", "Liquid"),
	("suspension", "Liquid"),
	("solution", "Liquid"),
	("drop", "Liquid"),
	("cream", "Topical"),
	("ointment", "Topical"),
	("gel", "Topical"),
]


def item_code_for(rec: dict) -> str:
	return f"MX-{rec['medex_id']}"


def _item_group(form: str) -> str:
	f = (form or "").lower()
	return next((g for key, g in FORM_GROUPS if key in f), "Other Medicine")


def import_items(path: str) -> dict:
	with open(path, encoding="utf-8") as fh:
		records = json.load(fh)
	created = updated = 0
	for rec in records:
		code = item_code_for(rec)
		is_new = not frappe.db.exists("Item", code)
		item = frappe.new_doc("Item") if is_new else frappe.get_doc("Item", code)
		base = rec["base_uom"]
		item.update(
			{
				"item_code": code,
				"item_name": f"{rec['brand']} {rec['strength']} {rec['dosage_form']}".replace("  ", " ")[:140],
				"item_group": _item_group(rec["dosage_form"]),
				"stock_uom": base,
				"is_stock_item": 1,
				"include_item_in_manufacturing": 0,
				"has_batch_no": 1,
				"has_expiry_date": 1,
				"create_new_batch": 0,
				"generic_name": rec["generic"],
				"strength": rec["strength"],
				"dosage_form": rec["dosage_form"],
				"manufacturer_name": rec["manufacturer"],
				"medicine_category": rec["category"],
				"medex_id": str(rec["medex_id"]),
				"description": ", ".join(rec.get("drug_classes") or []) or rec["generic"],
			}
		)
		if rec["category"] == "controlled" and not item.get("max_qty_per_sale"):
			item.max_qty_per_sale = 30
		if is_new:
			item.set("uoms", [{"uom": base, "conversion_factor": 1}])
			if rec.get("strip_size") and rec["strip_size"] > 1:
				item.append("uoms", {"uom": "Strip", "conversion_factor": rec["strip_size"]})
			if rec.get("box_size") and rec["box_size"] > 1 and rec["box_size"] != rec.get("strip_size"):
				item.append("uoms", {"uom": "Box", "conversion_factor": rec["box_size"]})
			item.insert()
			created += 1
		else:
			item.save()
			updated += 1
		_set_price(code, base, rec["unit_price"])
	frappe.db.commit()
	return {"created": created, "updated": updated}


def _set_price(item_code: str, uom: str, rate: float, batch_no: str | None = None):
	"""One price per item+UOM (no batch) plus optional batch-specific prices (different MRP)."""
	values = {"item_code": item_code, "price_list": PRICE_LIST, "uom": uom}
	lookup = values | {"batch_no": batch_no or ["is", "not set"]}
	if name := frappe.db.get_value("Item Price", lookup):
		frappe.db.set_value("Item Price", name, "price_list_rate", rate)
	else:
		frappe.get_doc({"doctype": "Item Price", **values, "batch_no": batch_no, "price_list_rate": rate}).insert()


def load_trial_opening_stock(company: str, path: str = "/workspace/trial/data/medex-sample.json") -> dict:
	"""Two batches per item in Sellable: one near expiry (75 days) and one long-dated (18 months).
	Every 10th item's long-dated batch has a 10% higher MRP, to test batch-wise pricing.
	Quantities and costs are invented test data."""
	abbr = frappe.db.get_value("Company", company, "abbr")
	warehouse = f"Sellable - {abbr}"
	with open(path, encoding="utf-8") as fh:
		records = json.load(fh)

	rows = []
	for i, rec in enumerate(records):
		code = item_code_for(rec)
		mrp = flt(rec["unit_price"])
		per_pack = rec.get("box_size") or (100 if rec["base_uom"] == "Pcs" else 12)
		batches = [
			(f"{code}-N", add_days(today(), 75), mrp, max(int(per_pack * 0.3), 3)),
			(f"{code}-L", add_days(today(), 540), round(mrp * 1.1, 2) if i % 10 == 0 else mrp, per_pack * 2),
		]
		for batch_id, expiry, batch_mrp, qty in batches:
			if not frappe.db.exists("Batch", batch_id):
				frappe.get_doc(
					{"doctype": "Batch", "batch_id": batch_id, "item": code, "expiry_date": expiry, "mrp": batch_mrp}
				).insert()
			# A different batch MRP lives on Batch.mrp only (mirrored to POS Awesome by pharmacy_bd.batch);
			# never as a batch-specific Item Price, which POS Awesome would apply to every batch.
			rows.append(
				{
					"item_code": code,
					"warehouse": warehouse,
					"qty": qty,
					"valuation_rate": round(batch_mrp * 0.8, 4),  # assumed 20% margin
					"use_serial_batch_fields": 1,
					"batch_no": batch_id,
				}
			)

	docs = []
	for start in range(0, len(rows), 200):
		sr = frappe.get_doc(
			{
				"doctype": "Stock Reconciliation",
				"company": company,
				"purpose": "Opening Stock",
				"expense_account": f"Temporary Opening - {abbr}",
				"items": rows[start : start + 200],
			}
		)
		sr.insert()
		sr.submit()
		frappe.db.commit()
		docs.append(sr.name)
	return {"rows": len(rows), "reconciliations": docs}
