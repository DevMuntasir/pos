"""Flutter API. Session authentication and normal Frappe permissions apply.

Never accept client-supplied invoice documents, prices, warehouses or verifier IDs.
All writes use ERPNext's document lifecycle; Frappe commits successful POSTs.
"""
import re

import frappe
from frappe.sessions import get_csrf_token
from frappe.utils import cint, flt, getdate, now_datetime, today

from pharmacy_bd.mobile.rules import check_medicine, number, validate_lines


def _user():
    if frappe.session.user == "Guest":
        frappe.throw("Please sign in", frappe.AuthenticationError)
    return frappe.session.user


def _profile(name):
    user = _user()
    doc = frappe.get_doc("POS Profile", name)
    doc.check_permission("read")
    if doc.disabled:
        frappe.throw("This counter is disabled")
    users = {row.user for row in doc.applicable_for_users}
    if users and user not in users and user != "Administrator":
        frappe.throw("You are not assigned to this counter", frappe.PermissionError)
    return doc


def _parse(value):
    return frappe.parse_json(value) if isinstance(value, str) else value


def _doctype():
    return "Sales Invoice" if frappe.db.get_single_value("POS Settings", "invoice_type") == "Sales Invoice" else "POS Invoice"


def _find_invoice(name):
    for doctype in ("Sales Invoice", "POS Invoice"):
        if frappe.db.exists(doctype, name):
            return frappe.get_doc(doctype, name)
    frappe.throw("Invoice not found", frappe.DoesNotExistError)


def _shift(profile):
    return frappe.db.get_value("POS Opening Entry", {
        "user": _user(), "pos_profile": profile, "docstatus": 1, "status": "Open",
    }, "name")


@frappe.whitelist()
def bootstrap():
    user = _user()
    profiles = []
    for row in frappe.get_list("POS Profile", filters={"disabled": 0}, fields=["name"], limit_page_length=100):
        try:
            doc = _profile(row.name)
        except frappe.PermissionError:
            continue
        profiles.append(dict(name=doc.name, company=doc.company, warehouse=doc.warehouse,
            currency=doc.currency, customer=doc.customer, allow_partial_payment=doc.allow_partial_payment,
            allow_discount_change=doc.allow_discount_change,
            payments=[r.mode_of_payment for r in doc.payments], opening_entry=_shift(doc.name)))
    return dict(user=user, full_name=frappe.db.get_value("User", user, "full_name"),
        pharmacist="Pharmacist" in frappe.get_roles(user), profiles=profiles, server_time=now_datetime(),
        csrf_token=get_csrf_token() if getattr(frappe.local, "request", None) else None)


def _batches(item, warehouse):
    from erpnext.stock.doctype.batch.batch import get_batch_qty
    result = []
    for batch in frappe.get_list("Batch", filters={"item": item, "disabled": 0},
            fields=["name", "expiry_date", "mrp"], order_by="expiry_date asc", limit_page_length=500):
        if batch.expiry_date and getdate(batch.expiry_date) < getdate(today()):
            continue
        qty = flt(get_batch_qty(batch_no=batch.name, warehouse=warehouse, item_code=item))
        if qty > 0:
            result.append(dict(batch_no=batch.name, expiry_date=batch.expiry_date, qty=qty, mrp=flt(batch.mrp)))
    return result


def _rate(item, profile, batch=None):
    filters = {"item_code": item, "price_list": profile.selling_price_list, "selling": 1}
    if batch:
        filters["batch_no"] = batch
    prices = frappe.get_list("Item Price", filters=filters,
        fields=["price_list_rate", "valid_from", "valid_upto", "batch_no", "uom"],
        order_by="valid_from desc", limit_page_length=100)
    stock_uom = frappe.db.get_value("Item", item, "stock_uom")
    for price in prices:
        if not batch and price.batch_no:
            continue
        if price.uom and price.uom != stock_uom:
            continue
        if price.valid_from and getdate(price.valid_from) > getdate(today()):
            continue
        if price.valid_upto and getdate(price.valid_upto) < getdate(today()):
            continue
        return flt(price.price_list_rate)
    if batch:
        return _rate(item, profile)
    frappe.throw(f"Set a valid stock-UOM price for {item} in {profile.selling_price_list}")


@frappe.whitelist()
def catalog(profile, search="", start=0, item_code=None):
    doc = _profile(profile)
    filters = {"disabled": 0, "is_sales_item": 1, "has_variants": 0}
    # Respect the counter's configured item groups, including their descendants.
    if doc.item_groups:
        from frappe.utils.nestedset import get_descendants_of
        groups = set()
        for row in doc.item_groups:
            groups.add(row.item_group)
            groups.update(get_descendants_of("Item Group", row.item_group))
        filters["item_group"] = ["in", list(groups)]
    or_filters = None
    if item_code:
        filters["name"] = str(item_code)[:140]
    if search and not item_code:
        term = f"%{str(search)[:100]}%"
        or_filters = [["Item", field, "like", term] for field in ("item_code", "item_name", "generic_name")]
        codes = frappe.get_all("Item Barcode", filters={"barcode": str(search)[:100]}, pluck="parent")
        if codes:
            or_filters.append(["Item", "name", "in", codes])
    items = frappe.get_list("Item", filters=filters, or_filters=or_filters,
        fields=["name as item_code", "item_name", "generic_name", "strength", "stock_uom", "item_group",
            "medicine_category", "has_batch_no", "has_serial_no", "max_qty_per_sale", "shelf_location"],
        order_by="item_name asc", start=max(0, cint(start)), limit_page_length=40)
    for item in items:
        item.batches = _batches(item.item_code, doc.warehouse) if item.has_batch_no else []
        item.qty = sum(b["qty"] for b in item.batches) if item.has_batch_no else flt(
            frappe.db.get_value("Bin", {"item_code": item.item_code, "warehouse": doc.warehouse}, "actual_qty"))
        try:
            item.rate = _rate(item.item_code, doc)
            item.price_error = None
        except frappe.ValidationError:
            item.rate, item.price_error = 0, "Price not configured"
            frappe.clear_messages()
        for batch in item.batches:
            try:
                batch["rate"] = _rate(item.item_code, doc, batch["batch_no"])
            except frappe.ValidationError:
                batch["rate"] = None
                frappe.clear_messages()
        if item.price_error:
            priced = next((b for b in item.batches if b.get("rate") is not None), None)
            if priced:
                item.rate = priced["rate"]
                item.price_error = None
    return dict(items=items, has_more=len(items) == 40, fetched_at=now_datetime())


@frappe.whitelist()
def scan_item(profile, barcode):
    _profile(profile)
    value = str(barcode).strip()[:140]
    codes = set(frappe.get_all("Item Barcode", filters={"barcode": value}, pluck="parent", limit_page_length=3))
    if not codes and frappe.db.exists("Item", value):
        codes.add(value)
    if len(codes) != 1:
        frappe.throw("Barcode not found or assigned to multiple medicines. Search and select the medicine.")
    rows = catalog(profile, item_code=codes.pop())["items"]
    if not rows:
        frappe.throw("This medicine is unavailable or not allowed at this counter")
    return rows[0]


@frappe.whitelist()
def customers(search=""):
    _user()
    term = f"%{str(search)[:100]}%"
    return frappe.get_list("Customer", filters={"disabled": 0},
        or_filters=[["name", "like", term], ["customer_name", "like", term], ["mobile_no", "like", term]],
        fields=["name", "customer_name", "mobile_no"], limit_page_length=30)


def _invoice(profile, payload, quote=False):
    p = _profile(profile)
    if not _shift(profile):
        frappe.throw("Open your shift before making a sale")
    lines = payload.get("items")
    try:
        validate_lines(lines)
    except ValueError as exc:
        frappe.throw(str(exc))
    customer = payload.get("customer") or p.customer
    frappe.get_doc("Customer", customer).check_permission("read")
    doc = frappe.new_doc(_doctype())
    doc.update(dict(pos_profile=p.name, company=p.company, customer=customer, is_pos=1,
        update_stock=1, is_created_using_pos=1, currency=p.currency, selling_price_list=p.selling_price_list,
        set_warehouse=p.warehouse, cost_center=p.cost_center, disable_rounded_total=1,
        rx_patient_name=str(payload.get("patient", ""))[:140],
        rx_doctor_name=str(payload.get("doctor", ""))[:140]))
    if payload.get("verify_prescription"):
        if "Pharmacist" not in frappe.get_roles():
            frappe.throw("Sign in as a pharmacist to verify prescriptions", frappe.PermissionError)
        doc.rx_verified_by = _user()
    for line in lines:
        item = frappe.get_doc("Item", line["item_code"])
        item.check_permission("read")
        if item.disabled or not item.is_sales_item or item.has_serial_no:
            frappe.throw("Item unavailable or requires serial-number workflow")
        if p.item_groups:
            from frappe.utils.nestedset import get_descendants_of
            allowed = {r.item_group for r in p.item_groups}
            for group in list(allowed):
                allowed.update(get_descendants_of("Item Group", group))
            if item.item_group not in allowed:
                frappe.throw("Item is not allowed at this counter")
        batch = line.get("batch_no")
        if item.has_batch_no and not batch:
            frappe.throw("Select an available batch")
        rate = _rate(item.name, p, batch)
        discount = flt(line.get("discount_percentage"))
        if discount and not p.allow_discount_change:
            frappe.throw("Discount changes are disabled for this counter")
        doc.append("items", dict(item_code=item.name, qty=flt(line["qty"]), uom=item.stock_uom,
            conversion_factor=1, warehouse=p.warehouse, batch_no=batch,
            use_serial_batch_fields=1, price_list_rate=rate,
            rate=rate * (1 - discount / 100), discount_percentage=discount))
    doc.set_missing_values()
    doc.calculate_taxes_and_totals()
    if not quote:
        try:
            expected = number(payload.get("expected_total"), "Confirmed invoice total")
        except ValueError as exc:
            frappe.throw(str(exc))
        if abs(expected - flt(doc.grand_total)) > 0.01:
            frappe.throw("Prices or taxes have changed. Refresh and confirm the new total before selling.")
    doc.set("payments", [])
    paid = 0
    for payment in payload.get("payments", []):
        mode = payment.get("mode_of_payment")
        if mode not in {r.mode_of_payment for r in p.payments}:
            frappe.throw("Payment method not allowed at this counter")
        try:
            amount = number(payment.get("amount"), "Payment")
        except ValueError as exc:
            frappe.throw(str(exc))
        if amount:
            doc.append("payments", dict(mode_of_payment=mode, amount=amount))
            paid += amount
    if not quote and paid < flt(doc.grand_total) - 0.01:
        if not p.allow_partial_payment or customer == p.customer:
            frappe.throw("Select a named customer and enable partial payments for due sales")
    if paid > flt(doc.grand_total) + 0.01:
        frappe.throw("Payments exceed total. Enter received cash separately in the app")
    return doc


@frappe.whitelist(methods=["POST"])
def quote(profile, payload):
    doc = _invoice(profile, _parse(payload), quote=True)
    return dict(grand_total=doc.grand_total, net_total=doc.net_total,
        taxes=doc.total_taxes_and_charges, currency=doc.currency)


@frappe.whitelist(methods=["POST"])
def checkout(profile, payload, request_id):
    _profile(profile)
    if not re.fullmatch(r"[A-Za-z0-9_-]{16,80}", str(request_id)):
        frappe.throw("Invalid sale request ID")
    # Unique database field + transaction lock make network retries safe.
    lock_key = f"mobile-pos:{frappe.local.site}:{request_id}"
    with frappe.cache.lock(lock_key, timeout=60, blocking_timeout=10):
        existing = None
        for doctype in ("Sales Invoice", "POS Invoice"):
            existing = frappe.db.get_value(doctype, {"mobile_request_id": request_id}, ["name", "owner"], as_dict=True)
            if existing:
                break
        if existing:
            if existing.owner != _user():
                frappe.throw("Sale belongs to another cashier", frappe.PermissionError)
            return invoice(existing.name)
        with frappe.cache.lock(f"mobile-shift:{frappe.local.site}:{_user()}", timeout=60, blocking_timeout=10):
            doc = _invoice(profile, _parse(payload))
            doc.mobile_request_id = request_id
            doc.insert()
            if abs(flt(_parse(payload).get("expected_total")) - flt(doc.grand_total)) > 0.01:
                frappe.throw("ERPNext recalculated the total. Refresh the quote and confirm again.")
            doc.submit()
            # Keep the lock until the unique request ID becomes visible to other requests.
            frappe.db.commit()
            return invoice(doc.name)


@frappe.whitelist()
def invoices(profile, search=""):
    _profile(profile)
    return frappe.get_list(_doctype(), filters={"pos_profile": profile, "docstatus": 1, "is_pos": 1},
        or_filters=[["name", "like", f"%{str(search)[:100]}%"], ["customer_name", "like", f"%{str(search)[:100]}%"]],
        fields=["name", "customer", "customer_name", "grand_total", "outstanding_amount", "posting_date", "is_return"],
        order_by="creation desc", limit_page_length=50)


@frappe.whitelist()
def invoice(name):
    _user()
    doc = _find_invoice(name)
    doc.check_permission("read")
    _profile(doc.pos_profile)
    return dict(name=doc.name, doctype=doc.doctype, customer=doc.customer, customer_name=doc.customer_name,
        grand_total=doc.grand_total, outstanding_amount=doc.outstanding_amount, currency=doc.currency,
        posting_date=doc.posting_date, is_return=doc.is_return,
        items=[dict(item_code=r.item_code, item_name=r.item_name, qty=r.qty, rate=r.rate,
            amount=r.amount, batch_no=r.batch_no) for r in doc.items],
        payments=[dict(mode_of_payment=r.mode_of_payment, amount=r.amount) for r in doc.payments])


@frappe.whitelist(methods=["POST"])
def open_shift(profile, balances):
    p = _profile(profile)
    existing = _shift(profile)
    if existing:
        return existing
    values = _parse(balances)
    doc = frappe.new_doc("POS Opening Entry")
    doc.update(dict(pos_profile=profile, company=p.company, user=_user(),
        period_start_date=now_datetime(), posting_date=today()))
    for row in p.payments:
        try:
            amount = number(values.get(row.mode_of_payment, 0), "Opening balance")
        except ValueError as exc:
            frappe.throw(str(exc))
        doc.append("balance_details", dict(mode_of_payment=row.mode_of_payment, opening_amount=amount))
    doc.insert()
    doc.submit()
    return doc.name


@frappe.whitelist()
def receipt(name):
    invoice(name)  # enforce tenant, profile and document access first
    return frappe.get_print(_find_invoice(name).doctype, name, print_format="Standard")


def _closing(profile):
    _profile(profile)
    opening = _shift(profile)
    if not opening:
        frappe.throw("No open shift found")
    from erpnext.accounts.doctype.pos_closing_entry.pos_closing_entry import make_closing_entry_from_opening
    source = frappe.get_doc("POS Opening Entry", opening)
    source.check_permission("read")
    doc = make_closing_entry_from_opening(source)
    # ERPNext helper aggregates sales; add the actual opening drawer balances.
    by_mode = {row.mode_of_payment: row for row in doc.payment_reconciliation}
    for row in source.balance_details:
        if row.mode_of_payment not in by_mode:
            by_mode[row.mode_of_payment] = doc.append("payment_reconciliation", {
                "mode_of_payment": row.mode_of_payment, "expected_amount": 0})
        target = by_mode[row.mode_of_payment]
        target.opening_amount = flt(row.opening_amount)
        target.expected_amount = flt(target.expected_amount) + flt(row.opening_amount)
    return doc


@frappe.whitelist()
def shift_summary(profile):
    doc = _closing(profile)
    return dict(opening_entry=doc.pos_opening_entry, grand_total=doc.grand_total,
        payments=[dict(mode_of_payment=r.mode_of_payment, expected_amount=r.expected_amount)
            for r in doc.payment_reconciliation])


@frappe.whitelist(methods=["POST"])
def close_shift(profile, balances):
    _profile(profile)
    with frappe.cache.lock(f"mobile-shift:{frappe.local.site}:{_user()}", timeout=60, blocking_timeout=10):
        doc = _closing(profile)
        values = _parse(balances)
        for row in doc.payment_reconciliation:
            try:
                row.closing_amount = number(values.get(row.mode_of_payment), "Closing balance")
            except ValueError as exc:
                frappe.throw(str(exc))
            row.difference = row.closing_amount - flt(row.expected_amount)
        doc.insert()
        doc.submit()
        frappe.db.commit()
        return dict(name=doc.name, status=doc.status)
