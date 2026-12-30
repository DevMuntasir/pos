"""SQL integration tests using temporary, clearly named rows on the LOCAL DEMO only.

No accounting/stock documents are posted. Fixture rows are removed in finally.
Never point this script at a customer tenant.
"""
import json
from pathlib import Path
import uuid
import frappe
import pymysql

frappe.init(site="central.localhost", sites_path="sites")
frappe.connect()
from pharmacy_bd.saas.reporting import (connection, collect_summary, invoice_detail,
    network_report, prepare_site, query, tenant_report)
from pharmacy_bd.saas.report_rules import report_filters

name = frappe.db.get_value("Pharmacy Tenant", {"site_name": "saas-demo.localhost"}, "name")
assert name, "Create the local saas-demo tenant before running this test"
doc = frappe.get_doc("Pharmacy Tenant", name)
assert doc.site_name == "saas-demo.localhost" and not doc.reporting_only
cfg = prepare_site(doc)
db = pymysql.connect(**cfg, cursorclass=pymysql.cursors.DictCursor, autocommit=False)
prefix = "REPORT-TEST-" + uuid.uuid4().hex[:12]
created = []


def insert(table, values):
    # table/columns are developer constants in this file, never external input.
    values = {"name": prefix + "-" + str(len(created)), **values}
    with db.cursor() as c:
        columns = ",".join("`" + k + "`" for k in values)
        placeholders = ",".join(["%s"] * len(values))
        c.execute(f"INSERT INTO `tab{table}` ({columns}) VALUES ({placeholders})", list(values.values()))
    created.append((table, values["name"]))
    return values["name"]


try:
    with db.cursor() as c:
        c.execute("SELECT name,default_currency FROM `tabCompany` ORDER BY creation LIMIT 1")
        company = c.fetchone()
        c.execute("SELECT name FROM `tabWarehouse` WHERE is_group=0 AND disabled=0 ORDER BY name LIMIT 3")
        warehouses = [r["name"] for r in c.fetchall()]
    assert company and company["default_currency"] == "BDT" and len(warehouses) == 3
    item = insert("Item", dict(item_code=prefix, item_name="Reporting fixture medicine", stock_uom="Pcs",
                               item_group="Medicines", is_stock_item=1, disabled=0, has_variants=0))
    for wh, qty, value in zip(warehouses, [20, 0, 5], [200, 0, 50]):
        insert("Bin", dict(item_code=prefix, warehouse=wh, company=company["name"], actual_qty=qty,
                           reserved_qty=3 if qty==20 else 0, projected_qty=qty, stock_value=value,
                           valuation_rate=10, stock_uom="Pcs"))
    filters = report_filters("2026-12-01", "2026-12-31")
    headers = []
    # Sale with cash change, refund, POS invoice and its consolidated copy,
    # cancelled/draft invoices and a regular non-POS sales invoice.
    cases = [("Sales Invoice",100,10,1,0,0,1,80,10),
             ("Sales Invoice",-20,-2,1,1,0,1,-20,0),
             ("POS Invoice",50,5,1,0,0,1,50,0),
             ("Sales Invoice",50,5,1,0,1,1,50,0),
             ("Sales Invoice",500,50,2,0,0,1,500,0),
             ("Sales Invoice",600,60,0,0,0,1,600,0),
             ("Sales Invoice",35,3.5,1,0,0,0,35,0)]
    for source, amount, qty, status, is_return, consolidated, is_pos, paid, change in cases:
        fields = dict(docstatus=status, company=company["name"], posting_date="2026-12-20",
            posting_time=["09:00:00","12:00:00","10:00:00","08:00:00","08:00:00","08:00:00","08:00:00"][len(headers)],
            currency="BDT", conversion_rate=1, base_grand_total=amount, base_rounded_total=amount,
            base_net_total=amount, grand_total=amount, rounded_total=amount, net_total=amount,
            base_paid_amount=paid, base_change_amount=change, paid_amount=paid, change_amount=change,
            base_write_off_amount=0, outstanding_amount=max(0,amount-paid+change), is_return=is_return,
            is_pos=is_pos, owner="Administrator", customer_name="Reporting test customer", status="Paid")
        if source == "Sales Invoice":
            fields.update(is_consolidated=consolidated, is_created_using_pos=is_pos, party_account_currency="BDT")
        header = insert(source, fields)
        headers.append((source,header))
        insert(source+" Item", dict(parent=header, parenttype=source, parentfield="items", idx=1,
            item_code=prefix, item_name="Reporting fixture medicine", qty=qty, stock_qty=qty,
            conversion_factor=1, uom="Pcs", stock_uom="Pcs", rate=10, base_net_amount=amount,
            net_amount=amount, warehouse=warehouses[0]))
        insert("Sales Invoice Payment", dict(parent=header, parenttype=source, parentfield="payments",idx=1,
            mode_of_payment="Card" if source=="POS Invoice" else "Cash", amount=paid,base_amount=paid))
    db.commit()
    report = collect_summary(cfg, filters)
    summary = report["summary"]
    assert summary["net_sales"] == 130, summary
    assert summary["gross_sales"] == 150 and summary["returns"] == 20, summary
    assert summary["invoices"] == 2 and summary["return_invoices"] == 1, summary
    assert summary["checkout_collected"] == 100 and summary["checkout_due"] == 30, summary
    assert summary["stock_value"] == 250 and summary["stocked_skus"] == 1, summary
    assert summary["low_stock_positions"] == 1 and summary["out_of_stock_positions"] == 1, summary
    assert {p["method"]: p["amount"] for p in report["payments"]} == {"Cash":50,"Card":50}
    print("PASS: POS sales, returns, cancellation/draft exclusion, consolidated invoice deduplication, cash change, stock valuation", flush=True)
    details = tenant_report(name, "medicines", **filters, search=prefix)
    medicine = details["rows"][0]
    assert medicine["sold_qty"] == 15 and medicine["returned_qty"] == 2 and medicine["net_qty"] == 13, medicine
    assert medicine["current_stock"] == 25 and medicine["net_amount"] == 130, medicine
    all_sales = collect_summary(cfg, {**filters, "channel":"all"})
    assert all_sales["summary"]["net_sales"] == 165
    usd = collect_summary(cfg, {**filters,"currency":"USD"})
    assert usd["summary"]["net_sales"] == 0 and usd["summary"]["stock_value"] == 0
    invoice = invoice_detail(name, headers[0][1], headers[0][0])
    assert invoice["items"][0]["stock_qty"] == 10 and invoice["payments"][0]["amount"] == 80
    out = tenant_report(name,"stock",**filters,stock_status="out",search=prefix)
    assert out["total"] == 1 and out["rows"][0]["actual_qty"] == 0
    literal = tenant_report(name,"stock",**filters,search="%' OR 1=1 --")
    assert literal["total"] == 0
    network = network_report(kind="sales",**filters,search="Reporting test customer",page_size=2)
    next_page = network_report(kind="sales",**filters,search="Reporting test customer",page_size=2,page=2)
    assert network["total"] == 3 and len(network["rows"]) == 2 and len(next_page["rows"]) == 1
    assert len({(r["source"],r["name"]) for r in network["rows"]+next_page["rows"]}) == 3
    assert [r["name"] for r in network["rows"]+next_page["rows"]] == [headers[1][1],headers[2][1],headers[0][1]]
    print("PASS: medicine stock UOM, invoice details, all-sales channel, currency isolation, stock filters, literal search, network pagination", flush=True)
    insert("Sales Invoice",dict(docstatus=1,company=company["name"],posting_date="2026-12-20",
        posting_time="15:00:00",currency="BDT",conversion_rate=1,is_pos=1,is_return=0,is_consolidated=0,
        base_grand_total=0.4,base_rounded_total=0,base_rounding_adjustment=-0.4,base_net_total=0.4,
        base_paid_amount=0,base_change_amount=0,base_write_off_amount=0))
    db.commit()
    assert collect_summary(cfg,filters)["summary"]["net_sales"] == 130
    print("PASS: mixed-hour invoice ordering and invoices rounded down to zero",flush=True)
    try:
        with connection(cfg) as readonly:
            with readonly.cursor() as c:
                c.execute("UPDATE `tabItem` SET modified=modified WHERE 1=0")
        raise AssertionError("Reporting connection allowed a write")
    except pymysql.err.OperationalError as exc:
        assert exc.args[0] == 1792, exc.args[0]
    print("PASS: reporting database connections enforce READ ONLY", flush=True)
finally:
    db.rollback()
    with db.cursor() as c:
        for table, row in reversed(created):
            c.execute(f"DELETE FROM `tab{table}` WHERE name=%s", (row,))
    db.commit()
    db.close()
    frappe.destroy()
    print("Temporary reporting fixtures removed", flush=True)
