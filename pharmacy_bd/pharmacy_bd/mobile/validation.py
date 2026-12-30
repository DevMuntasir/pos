"""Authoritative pharmacy checks for Flutter-created invoices."""
from collections import defaultdict

import frappe
from frappe.utils import flt, getdate, today

from pharmacy_bd.mobile.rules import check_medicine


def validate(doc, method=None):
    if not doc.get("mobile_request_id"):
        return
    if doc.is_return:
        frappe.throw("Use the supervised ERPNext return workflow for pharmacy returns")
    totals = defaultdict(float)
    for row in doc.items:
        totals[row.item_code] += flt(row.qty) * flt(row.conversion_factor or 1)
    verified = bool(doc.rx_verified_by and doc.rx_verified_by == frappe.session.user
        and "Pharmacist" in frappe.get_roles())
    for row in doc.items:
        item = frappe.get_cached_doc("Item", row.item_code)
        try:
            check_medicine(item.medicine_category, totals[item.name], flt(item.max_qty_per_sale),
                verified, doc.rx_patient_name, doc.rx_doctor_name)
        except ValueError as exc:
            frappe.throw(f"{item.item_name}: {exc}")
        if row.batch_no:
            batch = frappe.get_doc("Batch", row.batch_no)
            if batch.item != item.name or batch.disabled or (
                    batch.expiry_date and getdate(batch.expiry_date) < getdate(today())):
                frappe.throw(f"{item.item_name}: batch is unavailable or expired")
            if flt(batch.mrp) and flt(row.rate) / flt(row.conversion_factor or 1) > flt(batch.mrp) + 0.001:
                frappe.throw(f"{item.item_name}: rate exceeds batch MRP")
