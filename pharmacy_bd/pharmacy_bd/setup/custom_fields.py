"""Custom fields added by pharmacy_bd. Applied on install and on every migrate (idempotent)."""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

MEDICINE_CATEGORIES = "unknown\notc\nprescription\nantibiotic\ncontrolled"

_rx_fields = [
	{
		"fieldname": "pharmacy_rx_section",
		"label": "Prescription",
		"fieldtype": "Section Break",
		"insert_after": "items",
		"collapsible": 1,
	},
	{"fieldname": "rx_patient_name", "label": "Patient Name", "fieldtype": "Data", "insert_after": "pharmacy_rx_section"},
	{"fieldname": "rx_doctor_name", "label": "Doctor Name", "fieldtype": "Data", "insert_after": "rx_patient_name"},
	{"fieldname": "rx_doctor_bmdc_no", "label": "Doctor BMDC Reg. No.", "fieldtype": "Data", "insert_after": "rx_doctor_name"},
	{"fieldname": "rx_column", "fieldtype": "Column Break", "insert_after": "rx_doctor_bmdc_no"},
	{"fieldname": "rx_image", "label": "Prescription Image", "fieldtype": "Attach Image", "insert_after": "rx_column"},
	{
		"fieldname": "rx_verified_by",
		"label": "Rx Verified By (Pharmacist)",
		"fieldtype": "Link",
		"options": "User",
		"insert_after": "rx_image",
		"read_only": 1,
	},
]

CUSTOM_FIELDS = {
	"Item": [
		{
			"fieldname": "pharmacy_section",
			"label": "Medicine",
			"fieldtype": "Section Break",
			"insert_after": "description",
		},
		{"fieldname": "generic_name", "label": "Generic", "fieldtype": "Data", "insert_after": "pharmacy_section", "in_standard_filter": 1, "search_index": 1},
		{"fieldname": "strength", "label": "Strength", "fieldtype": "Data", "insert_after": "generic_name"},
		{"fieldname": "dosage_form", "label": "Dosage Form", "fieldtype": "Data", "insert_after": "strength", "in_standard_filter": 1},
		{"fieldname": "manufacturer_name", "label": "Manufacturer", "fieldtype": "Data", "insert_after": "dosage_form"},
		{"fieldname": "pharmacy_column", "fieldtype": "Column Break", "insert_after": "manufacturer_name"},
		{
			"fieldname": "medicine_category",
			"label": "Medicine Category",
			"fieldtype": "Select",
			"options": MEDICINE_CATEGORIES,
			"default": "unknown",
			"insert_after": "pharmacy_column",
			"in_list_view": 1,
			"in_standard_filter": 1,
			"description": "unknown: cannot be sold until classified. prescription/antibiotic: pharmacist must verify. controlled: prescription + pharmacist + register.",
		},
		{"fieldname": "max_qty_per_sale", "label": "Max Qty per Sale (stock UOM)", "fieldtype": "Float", "insert_after": "medicine_category", "depends_on": "eval:doc.medicine_category=='controlled'"},
		{"fieldname": "cold_chain", "label": "Cold Chain", "fieldtype": "Check", "insert_after": "max_qty_per_sale"},
		{"fieldname": "storage_note", "label": "Storage", "fieldtype": "Data", "insert_after": "cold_chain"},
		{"fieldname": "shelf_location", "label": "Shelf", "fieldtype": "Data", "insert_after": "storage_note"},
		{"fieldname": "dgda_reg_no", "label": "DGDA Reg. No.", "fieldtype": "Data", "insert_after": "shelf_location"},
		{"fieldname": "medex_id", "label": "MedEx ID", "fieldtype": "Data", "insert_after": "dgda_reg_no", "read_only": 1, "search_index": 1},
	],
	"Batch": [
		{"fieldname": "mrp", "label": "MRP (per stock UOM)", "fieldtype": "Currency", "insert_after": "expiry_date", "in_list_view": 1},
	],
	"Purchase Receipt Item": [
		{"fieldname": "bonus_qty", "label": "Bonus Qty", "fieldtype": "Float", "insert_after": "received_qty", "description": "Free units from the supplier; cost is spread over qty + bonus."},
	],
	"POS Invoice": _rx_fields,
	"Sales Invoice": _rx_fields,
}

# Stable client sale ID prevents duplicate invoices after a connection failure.
CUSTOM_FIELDS["POS Invoice"] = [*_rx_fields, {
	"fieldname": "mobile_request_id", "label": "Mobile Sale ID", "fieldtype": "Data",
	"read_only": 1, "no_copy": 1, "unique": 1, "search_index": 1,
}]
CUSTOM_FIELDS["Sales Invoice"] = list(CUSTOM_FIELDS["POS Invoice"])


def make_custom_fields():
	create_custom_fields(CUSTOM_FIELDS, update=True)
