"""Read-only tenant reporting, executed with tenant database credentials.

Connections never replace frappe.local or use the provisioning/root credential.
Only central operators can enter the HTTP endpoints. Site names come from owned
tenant records, and customer filters are always bound SQL parameters.
"""
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, time, timezone
from decimal import Decimal
import json
from pathlib import Path

import frappe
from frappe.utils import get_bench_path, now_datetime, today
from pharmacy_bd.saas.api import authorize, tenant_doc
from pharmacy_bd.saas.report_rules import aggregate_reports, page_filters, report_filters
from pharmacy_bd.saas.rules import site_name


def prepare_site(doc):
    expected = site_name(doc.subdomain, frappe.conf.get("saas_tenant_domain", "localhost"))
    if doc.site_name != expected or doc.site_name == frappe.local.site:
        raise ValueError("This pharmacy has no valid reporting connection.")
    sites = (Path(get_bench_path()) / "sites").resolve()
    path = (sites / doc.site_name).resolve()
    if path.parent != sites:
        raise ValueError("The pharmacy site path is outside this bench.")
    local = json.loads((path / "site_config.json").read_text())
    if not doc.provision_token or local.get("saas_provision_token") != doc.provision_token:
        raise ValueError("Site ownership verification failed.")
    common = json.loads((sites / "common_site_config.json").read_text())
    config = {**common, **local}
    return dict(host=config.get("db_host", "127.0.0.1"), port=int(config.get("db_port", 3306)),
                user=config.get("db_user") or config["db_name"], password=config["db_password"],
                database=config["db_name"], unix_socket=config.get("db_socket"))


@contextmanager
def connection(config):
    import pymysql
    db = pymysql.connect(**config, charset="utf8mb4", cursorclass=pymysql.cursors.DictCursor,
                         connect_timeout=3, read_timeout=12, write_timeout=5, autocommit=False)
    try:
        with db.cursor() as cursor:
            cursor.execute("SET SESSION TRANSACTION READ ONLY")
            cursor.execute("SET SESSION max_statement_time=10")
        db.begin()
        yield db
    finally:
        db.rollback()
        db.close()


def query(db, sql, params=None):
    with db.cursor() as cursor:
        cursor.execute(sql, params or {})
        return clean(cursor.fetchall())


def clean(value):
    if isinstance(value, dict):
        return {key: clean(val) for key, val in value.items()}
    if isinstance(value, (tuple, list)):
        return [clean(val) for val in value]
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    # posting_time is returned as timedelta by PyMySQL.
    from datetime import timedelta
    if isinstance(value, timedelta):
        hours, remainder = divmod(int(value.total_seconds()), 3600)
        minutes, seconds = divmod(remainder, 60)
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}" + (f".{value.microseconds:06d}" if value.microseconds else "")
    return value


def invoice_sql(channel):
    pos = "AND (s.is_pos=1 OR s.is_created_using_pos=1 OR COALESCE(s.pos_profile,'') <> '')" if channel == "pos" else ""
    sources = []
    for kind, table, condition in (
        ("Sales Invoice", "tabSales Invoice", "AND COALESCE(s.is_consolidated,0)=0 " + pos),
        ("POS Invoice", "tabPOS Invoice", ""),
    ):
        # Table names and conditions are constants, never request values.
        sources.append(f"""SELECT '{kind}' AS source, s.name, s.posting_date, s.posting_time,
            s.company, c.default_currency AS currency, s.customer_name, s.owner,
            s.pos_profile, s.is_return, s.status, s.conversion_rate,
            s.base_net_total AS net_revenue, s.base_discount_amount AS additional_discount,
            COALESCE(s.loyalty_amount,0)*COALESCE(s.conversion_rate,1) AS loyalty_redemption,
            CASE WHEN COALESCE(s.base_rounded_total,0) <> 0 OR COALESCE(s.base_rounding_adjustment,0) <> 0
                 THEN COALESCE(s.base_rounded_total,s.base_grand_total)
                 ELSE s.base_grand_total END AS amount,
            COALESCE(s.base_paid_amount,0)-COALESCE(s.base_change_amount,0) AS collected,
            COALESCE(s.base_write_off_amount,0) AS write_off,
            COALESCE(s.base_change_amount,0) AS change_amount,
            s.outstanding_amount AS recorded_outstanding, s.currency AS invoice_currency
            FROM `{table}` s JOIN `tabCompany` c ON c.name=s.company
            WHERE s.docstatus=1 {condition}
              AND s.posting_date BETWEEN %(start_date)s AND %(end_date)s
              AND c.default_currency=%(currency)s""")
    return " UNION ALL ".join(sources)


def item_sql(channel):
    invoices = invoice_sql(channel)
    return f"""SELECT x.source, x.name, x.posting_date, x.currency, x.company,
        d.item_code, d.item_name, d.stock_uom, d.uom, d.qty,
        COALESCE(d.stock_qty,d.qty*d.conversion_factor) AS stock_qty,
        d.base_net_amount AS net_amount, d.rate, d.batch_no, d.warehouse
        FROM ({invoices}) x JOIN `tabSales Invoice Item` d ON d.parent=x.name
          AND d.parenttype='Sales Invoice' WHERE x.source='Sales Invoice'
        UNION ALL
        SELECT x.source, x.name, x.posting_date, x.currency, x.company,
        d.item_code, d.item_name, d.stock_uom, d.uom, d.qty,
        COALESCE(d.stock_qty,d.qty*d.conversion_factor) AS stock_qty,
        d.base_net_amount AS net_amount, d.rate, d.batch_no, d.warehouse
        FROM ({invoices}) x JOIN `tabPOS Invoice Item` d ON d.parent=x.name
          AND d.parenttype='POS Invoice' WHERE x.source='POS Invoice'"""


def stock_sql():
    return """SELECT i.item_code, i.item_name, i.item_group, i.stock_uom, i.disabled AS item_disabled,
        COALESCE(w.disabled,0) AS warehouse_disabled,
        COALESCE(b.warehouse,'No warehouse') AS warehouse,
        COALESCE(b.actual_qty,0) AS actual_qty, COALESCE(b.reserved_qty,0) AS reserved_qty,
        COALESCE(b.projected_qty,0) AS projected_qty, COALESCE(b.stock_value,0) AS stock_value,
        COALESCE(b.valuation_rate,0) AS valuation_rate
        FROM `tabItem` i
        LEFT JOIN `tabBin` b ON b.item_code=i.item_code
        LEFT JOIN `tabWarehouse` w ON w.name=b.warehouse
        LEFT JOIN `tabCompany` c ON c.name=w.company
        WHERE i.is_stock_item=1 AND i.has_variants=0
          AND (c.default_currency=%(currency)s OR (b.name IS NULL AND
              EXISTS (SELECT 1 FROM `tabCompany` co WHERE co.default_currency=%(currency)s)))"""


def collect_summary(config, filters):
    params = {**filters, "low_stock": 10}
    invoices, items, stock = invoice_sql(filters["channel"]), item_sql(filters["channel"]), stock_sql()
    with connection(config) as db:
        summary = query(db, f"""SELECT
            COALESCE(SUM(CASE WHEN is_return=0 THEN amount ELSE 0 END),0) AS gross_sales,
            COALESCE(-SUM(CASE WHEN is_return=1 THEN amount ELSE 0 END),0) AS returns,
            COALESCE(SUM(amount),0) AS net_sales, COALESCE(SUM(net_revenue),0) AS net_revenue,
            COALESCE(SUM(collected),0) AS checkout_collected,
            COALESCE(SUM(CASE WHEN is_return=0 THEN GREATEST(amount-collected-write_off-loyalty_redemption,0) ELSE 0 END),0) AS checkout_due,
            COALESCE(SUM(is_return=0),0) AS invoices, COALESCE(SUM(is_return=1),0) AS return_invoices
            FROM ({invoices}) i""", params)[0]
        summary.update(query(db, f"""SELECT COALESCE(SUM(stock_value),0) AS stock_value,
            COUNT(DISTINCT CASE WHEN actual_qty>0 THEN item_code END) AS stocked_skus,
            COALESCE(SUM(actual_qty>0 AND actual_qty<=%(low_stock)s),0) AS low_stock_positions,
            COALESCE(SUM(actual_qty<=0),0) AS out_of_stock_positions FROM ({stock}) s""", params)[0])
        daily = query(db, f"""SELECT posting_date AS date, SUM(amount) AS net_sales,
            COUNT(*) AS invoices FROM ({invoices}) i GROUP BY posting_date ORDER BY posting_date""", params)
        payments = payment_rows(db, invoices, params)
        top = query(db, f"""SELECT item_code, MAX(item_name) AS item_name, stock_uom,
            SUM(stock_qty) AS quantity, SUM(net_amount) AS net_amount
            FROM ({items}) d GROUP BY item_code,stock_uom ORDER BY net_amount DESC LIMIT 5""", params)
        currencies = query(db, "SELECT DISTINCT default_currency AS currency FROM `tabCompany` ORDER BY default_currency")
    return dict(available=True, summary=summary, daily=daily, payments=payments, top_medicines=top,
                currencies=[row["currency"] for row in currencies], fetched_at=datetime.now(timezone.utc).isoformat())


def payment_rows(db, invoices, params):
    # Child payments are grouped per invoice/method before subtracting cash change once.
    return query(db, f"""SELECT method, SUM(tendered-CASE WHEN method='Cash' THEN change_amount ELSE 0 END) AS amount
        FROM (SELECT i.source,i.name,p.mode_of_payment AS method,
            SUM(p.amount*i.conversion_rate) AS tendered, MAX(i.change_amount) AS change_amount
            FROM ({invoices}) i JOIN `tabSales Invoice Payment` p ON p.parent=i.name
              AND p.parenttype=i.source
            GROUP BY i.source,i.name,p.mode_of_payment) q GROUP BY method ORDER BY amount DESC""", params)


def validated_filters(**values):
    try:
        values["end_date"] = values.get("end_date") or today()
        values["start_date"] = values.get("start_date") or date.fromisoformat(values["end_date"]).replace(day=1).isoformat()
        return report_filters(**values)
    except (ValueError, TypeError) as exc:
        frappe.throw(str(exc))


@frappe.whitelist()
def overview(start_date=None, end_date=None, currency="BDT", channel="pos", refresh=0):
    authorize()
    try:
        refresh = int(refresh)
        if refresh not in (0, 1):
            raise ValueError
    except (ValueError, TypeError):
        frappe.throw("Refresh must be 0 or 1.")
    filters = validated_filters(start_date=start_date, end_date=end_date, currency=currency, channel=channel)
    docs = [frappe.get_doc("Pharmacy Tenant", name) for name in
            frappe.get_all("Pharmacy Tenant", pluck="name", order_by="creation desc")]
    reports, pending = [], []
    for doc in docs:
        row = dict(tenant=doc.name, pharmacy_name=doc.pharmacy_name, site_name=doc.site_name,
                   status=doc.status, reporting_only=bool(doc.get("reporting_only")))
        if doc.status not in {"Active", "Past Due", "Suspended"}:
            reports.append({**row, "available": False, "error": "Pharmacy setup is not complete."})
            continue
        key = "saas:overview:" + doc.name + ":" + ":".join(filters.values())
        try:
            config = prepare_site(doc)  # Verify ownership even when returning a cached report.
            cached = None if int(refresh) else frappe.cache.get_value(key)
            if cached:
                reports.append({**row, **cached, "cached": True})
            else:
                pending.append((row, config, key))
        except Exception:
            reports.append({**row, "available": False, "error": "Reporting connection unavailable. Check this pharmacy's setup."})
    # Each thread has its own database connection and receives plain values only.
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = {executor.submit(collect_summary, config, filters): (row, key) for row, config, key in pending}
        for future in as_completed(futures):
            row, key = futures[future]
            try:
                report = future.result()
                frappe.cache.set_value(key, report, expires_in_sec=60)
                reports.append({**row, **report, "cached": False})
            except Exception:
                reports.append({**row, "available": False, "error": "Live report unavailable. The pharmacy may be offline; retry refresh."})
    reports.sort(key=lambda r: r["pharmacy_name"].casefold())
    result = aggregate_reports(reports)
    result.update(filters=filters, pharmacies=reports, generated_at=str(now_datetime()),
                  currencies=sorted({currency} | {c for row in reports for c in row.get("currencies", [])}))
    return result


def fetch_detail(config, filters, paging, kind, warehouse=""):
    channel = filters["channel"]
    stock_status = paging["stock_status"]
    params = {**filters, **paging, "limit": paging["page_size"], "warehouse": warehouse}
    with connection(config) as db:
        if kind == "sales":
            base = f"""SELECT * FROM ({invoice_sql(channel)}) i
                WHERE (i.name LIKE %(pattern)s ESCAPE '!' OR
                       i.customer_name LIKE %(pattern)s ESCAPE '!')"""
            order = "posting_date DESC, posting_time DESC, BINARY name DESC, BINARY source DESC"
        elif kind == "medicines":
            base = f"""SELECT d.item_code, MAX(d.item_name) AS item_name, d.stock_uom,
                SUM(CASE WHEN d.stock_qty>0 THEN d.stock_qty ELSE 0 END) AS sold_qty,
                -SUM(CASE WHEN d.stock_qty<0 THEN d.stock_qty ELSE 0 END) AS returned_qty,
                SUM(d.stock_qty) AS net_qty, SUM(d.net_amount) AS net_amount,
                COALESCE((SELECT SUM(s.actual_qty) FROM ({stock_sql()}) s
                          WHERE s.item_code=d.item_code),0) AS current_stock
                FROM ({item_sql(channel)}) d
                WHERE (d.item_code LIKE %(pattern)s ESCAPE '!' OR d.item_name LIKE %(pattern)s ESCAPE '!')
                GROUP BY d.item_code,d.stock_uom"""
            order = "net_amount DESC, BINARY item_code, BINARY stock_uom"
        else:
            condition = {"all": "1=1", "low": "actual_qty>0 AND actual_qty<=%(low_stock)s",
                         "out": "actual_qty<=0"}[stock_status]
            base = f"""SELECT * FROM ({stock_sql()}) s WHERE ({condition})
                AND (item_code LIKE %(pattern)s ESCAPE '!' OR item_name LIKE %(pattern)s ESCAPE '!')
                AND (%(warehouse)s='' OR warehouse=%(warehouse)s)"""
            order = "actual_qty ASC, BINARY item_code, BINARY warehouse"
        total = query(db, f"SELECT COUNT(*) AS total FROM ({base}) report", params)[0]["total"]
        rows = query(db, f"SELECT * FROM ({base}) report ORDER BY {order} LIMIT %(limit)s OFFSET %(offset)s", params)
        warehouses = query(db, """SELECT w.name FROM `tabWarehouse` w JOIN `tabCompany` c ON c.name=w.company
            WHERE w.disabled=0 AND w.is_group=0 AND c.default_currency=%(currency)s ORDER BY w.name""", params)
    return dict(rows=rows, total=total, warehouses=[w["name"] for w in warehouses])


@frappe.whitelist()
def tenant_report(tenant, kind="sales", start_date=None, end_date=None, currency="BDT", channel="pos",
                  page=1, page_size=25, search="", stock_status="all", low_stock=10, warehouse=""):
    doc = tenant_doc(tenant)
    if doc.status not in {"Active", "Past Due", "Suspended"}:
        frappe.throw("Complete pharmacy setup before opening reports.")
    filters = validated_filters(start_date=start_date, end_date=end_date, currency=currency, channel=channel)
    try:
        paging = page_filters(page, page_size, search, stock_status, low_stock)
    except ValueError as exc:
        frappe.throw(str(exc))
    if kind not in {"sales", "medicines", "stock"}:
        frappe.throw("Unknown report.")
    if len(str(warehouse)) > 140:
        frappe.throw("Invalid warehouse.")
    try:
        report = fetch_detail(prepare_site(doc), filters, paging, kind, warehouse)
        return dict(tenant=tenant, pharmacy_name=doc.pharmacy_name, kind=kind, **report,
                    page=paging["page"], page_size=paging["page_size"], filters=filters,
                    generated_at=str(now_datetime()))
    except (frappe.PermissionError, frappe.ValidationError):
        raise
    except Exception:
        frappe.throw("Could not read this pharmacy's report. Check its connection and try again.")


@frappe.whitelist()
def network_report(tenant="", kind="sales", start_date=None, end_date=None, currency="BDT", channel="pos",
                   page=1, page_size=25, search="", stock_status="all", low_stock=10, warehouse=""):
    authorize()
    if tenant:
        return tenant_report(tenant, kind, start_date, end_date, currency, channel,
                             page, page_size, search, stock_status, low_stock, warehouse)
    filters = validated_filters(start_date=start_date, end_date=end_date, currency=currency, channel=channel)
    try:
        paging = page_filters(page, page_size, search, stock_status, low_stock)
    except ValueError as exc:
        frappe.throw(str(exc))
    if kind not in {"sales", "medicines", "stock"}:
        frappe.throw("Unknown report.")
    prefix = paging["offset"] + paging["page_size"]
    if prefix > 2000:
        frappe.throw("Select a pharmacy to browse beyond the first 2,000 network records.")
    if warehouse:
        frappe.throw("Choose a pharmacy before filtering by warehouse.")
    tasks, unavailable = [], []
    for name in frappe.get_all("Pharmacy Tenant", filters={"status": ["in", ["Active", "Past Due", "Suspended"]]}, pluck="name"):
        doc = frappe.get_doc("Pharmacy Tenant", name)
        try:
            tasks.append((doc.name, doc.pharmacy_name, prepare_site(doc)))
        except Exception:
            unavailable.append(dict(tenant=name, pharmacy_name=doc.pharmacy_name))
    rows, total = [], 0
    # Exact global pagination: the first K records from each partition contain
    # every candidate for the first K records of the merged ordering.
    prefix_paging = {**paging, "offset": 0, "page_size": prefix}
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = {executor.submit(fetch_detail, cfg, filters, prefix_paging, kind): (name, label)
                   for name, label, cfg in tasks}
        for future in as_completed(futures):
            name, label = futures[future]
            try:
                result = future.result()
                total += result["total"]
                rows.extend({**row, "tenant": name, "pharmacy_name": label} for row in result["rows"])
            except Exception:
                unavailable.append(dict(tenant=name, pharmacy_name=label))
    if kind == "sales":
        rows.sort(key=lambda r: (r["posting_date"], r["posting_time"], r["name"], r["source"], r["tenant"]), reverse=True)
    elif kind == "medicines":
        rows.sort(key=lambda r: (-r["net_amount"], r["item_code"], r["stock_uom"], r["tenant"]))
    else:
        rows.sort(key=lambda r: (r["actual_qty"], r["item_code"], r["warehouse"], r["tenant"]))
    return dict(kind=kind, rows=rows[paging["offset"]:prefix], total=total,
                page=paging["page"], page_size=paging["page_size"], filters=filters,
                warehouses=[], unavailable=unavailable, generated_at=str(now_datetime()))


@frappe.whitelist()
def invoice_detail(tenant, invoice, source="Sales Invoice"):
    doc = tenant_doc(tenant)
    if source not in {"Sales Invoice", "POS Invoice"} or len(str(invoice)) > 140:
        frappe.throw("Invalid invoice.")
    # This drilldown deliberately has no date filter: the selected invoice is bound by name.
    params = dict(name=invoice)
    try:
        with connection(prepare_site(doc)) as db:
            # source is validated against the fixed allowlist above.
            headers = query(db, f"""SELECT name,posting_date,customer_name,company,currency,grand_total,
                rounded_total,net_total,total_taxes_and_charges,discount_amount,paid_amount,
                change_amount,outstanding_amount,is_return,owner,pos_profile,status
                FROM `tab{source}` WHERE name=%(name)s AND docstatus=1""", params)
            if not headers:
                frappe.throw("Submitted invoice not found.")
            items = query(db, f"""SELECT item_code,item_name,qty,uom,stock_qty,stock_uom,rate,
                net_amount,batch_no,warehouse FROM `tab{source} Item`
                WHERE parent=%(name)s ORDER BY idx LIMIT 1001""", params)
            payments = query(db, """SELECT mode_of_payment,amount FROM `tabSales Invoice Payment`
                WHERE parent=%(name)s AND parenttype=%(source)s ORDER BY idx""", {**params, "source": source})
        return dict(invoice=headers[0], items=items[:1000], truncated=len(items)>1000, payments=payments)
    except frappe.ValidationError:
        raise
    except Exception:
        frappe.throw("Could not load this invoice. Check the pharmacy connection.")
