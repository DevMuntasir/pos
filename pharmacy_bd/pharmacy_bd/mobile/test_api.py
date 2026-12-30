"""Local integration smoke test; all document changes are rolled back.

bench --site pharmacy-a.localhost execute pharmacy_bd.mobile.test_api.run_smoke
"""
import frappe

from pharmacy_bd.mobile import api


def run_smoke():
    result = {}
    try:
        frappe.set_user("Administrator")
        config = api.bootstrap()
        assert config["profiles"], "Create a pharmacy POS Profile first"
        profile = config["profiles"][0]
        result["bootstrap"] = profile["name"]
        catalog = api.catalog(profile["name"])
        result["catalog_count"] = len(catalog["items"])
        if catalog["items"]:
            code = catalog["items"][0]["item_code"]
            assert api.scan_item(profile["name"], code)["item_code"] == code
            result["barcode_lookup"] = "ok"
        api.customers()
        result["customers"] = "ok"
        if not profile["opening_entry"]:
            api.open_shift(profile["name"], {"Cash": 100})
        result["opening"] = "ok"
        summary = api.shift_summary(profile["name"])
        assert any(p["mode_of_payment"] == "Cash" and p["expected_amount"] >= 100 for p in summary["payments"])
        result["closing_summary"] = "ok"
        for item in catalog["items"]:
            if item["medicine_category"] != "otc" or item["qty"] < 1 or item["price_error"]:
                continue
            batch = item["batches"][0] if item["batches"] else None
            rate = batch["rate"] if batch else item["rate"]
            payload = dict(customer=profile["customer"], items=[dict(item_code=item["item_code"], qty=1,
                batch_no=batch["batch_no"] if batch else None)], payments=[dict(mode_of_payment="Cash", amount=rate)])
            quote = api.quote(profile["name"], payload)
            payload["payments"][0]["amount"] = quote["grand_total"]
            payload["expected_total"] = quote["grand_total"]
            doc = api._invoice(profile["name"], payload)
            doc.mobile_request_id = "mobile-smoke-rollback-0001"
            doc.insert()
            doc.submit()
            assert doc.docstatus == 1
            result["invoice_submit"] = doc.name
            assert api.invoice(doc.name)["grand_total"] == quote["grand_total"]
            # Retry returns the exact original invoice even when submitted twice.
            retry = api.checkout(profile["name"], payload, doc.mobile_request_id)
            assert retry["name"] == doc.name
            result["idempotent_retry"] = "ok"
            original_commit = frappe.db.commit
            frappe.db.commit = lambda: None
            try:
                closing = api.close_shift(profile["name"], {
                    row["mode_of_payment"]: row["expected_amount"]
                    for row in api.shift_summary(profile["name"])["payments"]})
                result["closing_submit"] = closing["status"]
            finally:
                frappe.db.commit = original_commit
            break
        else:
            result["invoice_submit"] = "No priced OTC stock available"
        return result
    finally:
        frappe.db.rollback()
