"""Batch MRP.

Our source of truth is Batch.mrp. POS Awesome prices a selected batch from its own field
Batch.posa_batch_price, and it ignores Item Price.batch_no (it would take a batch-specific
Item Price as the item's price for every batch). So:
  - keep exactly one non-batch Item Price per item+UOM (the base MRP), and
  - mirror Batch.mrp into posa_batch_price whenever a batch is saved.
"""

import frappe


def sync_pos_batch_price(doc, method=None):
	if doc.meta.has_field("posa_batch_price") and doc.get("mrp"):
		doc.posa_batch_price = doc.mrp


def repair_batch_prices() -> dict:
	"""One-off fix for sites loaded before this rule: mirror MRP and drop batch-specific Item Prices."""
	updated = 0
	if frappe.get_meta("Batch").has_field("posa_batch_price"):
		for name, mrp in frappe.get_all("Batch", filters={"mrp": [">", 0]}, fields=["name", "mrp"], as_list=True):
			frappe.db.set_value("Batch", name, "posa_batch_price", mrp, update_modified=False)
			updated += 1
	removed = frappe.get_all("Item Price", filters={"batch_no": ["is", "set"]}, pluck="name")
	for name in removed:
		frappe.delete_doc("Item Price", name, ignore_permissions=True)
	frappe.db.commit()
	return {"batches_updated": updated, "batch_item_prices_removed": len(removed)}
