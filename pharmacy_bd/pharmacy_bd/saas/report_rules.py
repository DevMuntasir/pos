"""Pure validation and aggregation for central pharmacy reporting."""
from datetime import date
from decimal import Decimal
import re


def report_filters(start_date=None, end_date=None, currency="BDT", channel="pos"):
    end = str(end_date or date.today().isoformat())
    start = str(start_date or date.today().replace(day=1).isoformat())
    try:
        if not all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) for v in (start, end)):
            raise ValueError
        first, last = date.fromisoformat(start), date.fromisoformat(end)
    except (TypeError, ValueError):
        raise ValueError("Choose valid start and end dates (YYYY-MM-DD).") from None
    if first > last or (last - first).days > 365:
        raise ValueError("Choose a date range of at most 366 days, with start before end.")
    if not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency):
        raise ValueError("Choose a three-letter currency code.")
    if channel not in {"pos", "all"}:
        raise ValueError("Choose POS sales or all sales.")
    return dict(start_date=start, end_date=end, currency=currency, channel=channel)


def page_filters(page=1, page_size=25, search="", stock_status="all", low_stock=10):
    try:
        page, size, threshold = int(page), int(page_size), float(low_stock)
    except (ValueError, TypeError, OverflowError):
        raise ValueError("Invalid pagination or stock threshold.") from None
    if not 1 <= page <= 4000 or not 1 <= size <= 100 or not 0 <= threshold <= 1000000:
        raise ValueError("Page size must be 1-100 and stock threshold 0-1,000,000.")
    search = str(search or "").strip()
    if len(search) > 80:
        raise ValueError("Search is limited to 80 characters.")
    if stock_status not in {"all", "low", "out"}:
        raise ValueError("Unknown stock filter.")
    # Escape LIKE metacharacters. Search is literal, never SQL syntax.
    pattern = "%" + search.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"
    return dict(page=page, page_size=size, offset=(page - 1) * size,
                search=search, pattern=pattern, stock_status=stock_status, low_stock=threshold)


METRICS = ("gross_sales", "returns", "net_sales", "net_revenue", "checkout_collected",
           "checkout_due", "invoices", "return_invoices", "stock_value", "stocked_skus",
           "low_stock_positions", "out_of_stock_positions")


def aggregate_reports(reports):
    """Only combine successful reports in the requested company currency."""
    totals = {key: Decimal(0) for key in METRICS}
    daily, methods = {}, {}
    successful = 0
    for report in reports:
        if not report.get("available"):
            continue
        successful += 1
        for key in METRICS:
            totals[key] += Decimal(str(report["summary"].get(key) or 0))
        for row in report.get("daily", []):
            day = str(row["date"])
            target = daily.setdefault(day, dict(date=day, net_sales=Decimal(0), invoices=0))
            target["net_sales"] += Decimal(str(row["net_sales"] or 0))
            target["invoices"] += int(row["invoices"])
        for row in report.get("payments", []):
            key = row["method"]
            methods[key] = methods.get(key, Decimal(0)) + Decimal(str(row["amount"] or 0))
    return dict(summary={key: float(value) for key, value in totals.items()},
                daily=[dict(date=d["date"], net_sales=float(d["net_sales"]), invoices=d["invoices"])
                       for d in sorted(daily.values(), key=lambda row: row["date"])],
                payments=[dict(method=key, amount=float(value)) for key, value in
                          sorted(methods.items(), key=lambda pair: pair[1], reverse=True)],
                reporting_pharmacies=successful, unavailable_pharmacies=len(reports) - successful)
