from datetime import date
import unittest
from pharmacy_bd.saas.report_rules import aggregate_reports, page_filters, report_filters


class ReportRulesTest(unittest.TestCase):
    def test_valid_dates_and_currency(self):
        filters = report_filters("2026-12-01", "2026-12-31", "BDT", "pos")
        self.assertEqual(filters["start_date"], "2026-12-01")
        self.assertEqual(filters["channel"], "pos")

    def test_date_bounds_and_leap_year(self):
        report_filters("2024-01-01", "2024-12-31")
        for start, end in [("2026-02-30", "2026-03-01"), ("2026-12-31", "2026-12-01"),
                           ("2024-01-01", "2025-01-01"), ("2026-1-1", "2026-02-01")]:
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                report_filters(start, end)

    def test_rejects_sql_like_currency_and_unknown_channel(self):
        for code in ["bdt", "BDT'", "BDT;DROP", "BDT\n", None]:
            with self.subTest(currency=code), self.assertRaises(ValueError):
                report_filters("2026-12-01", "2026-12-31", code)
        with self.assertRaises(ValueError):
            report_filters("2026-12-01", "2026-12-31", channel="unsubmitted")

    def test_search_is_literal_and_bound(self):
        result = page_filters(2, 25, "50%_!")
        self.assertEqual(result["pattern"], "%50!%!_!!%")
        self.assertEqual(result["offset"], 25)
        self.assertEqual(page_filters(search="  test  ")["search"], "test")

    def test_rejects_invalid_paging_and_nonfinite_threshold(self):
        for values in [dict(page=0), dict(page_size=101), dict(page=-1), dict(low_stock="nan"),
                       dict(low_stock="inf"), dict(low_stock=-1), dict(search="a"*81),
                       dict(stock_status="unknown")]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                page_filters(**values)

    def test_aggregation_excludes_unavailable_pharmacies(self):
        reports = [dict(available=True, summary=dict(net_sales=100.1, invoices=2),
                        daily=[dict(date="2026-12-01", net_sales=100.1, invoices=2)],
                        payments=[dict(method="Cash", amount=70)]),
                   dict(available=True, summary=dict(net_sales=-20.1, return_invoices=1),
                        daily=[dict(date="2026-12-01", net_sales=-20.1, invoices=1)],
                        payments=[dict(method="Cash", amount=-20)]),
                   dict(available=False, summary=dict(net_sales=999999))]
        result = aggregate_reports(reports)
        self.assertEqual(result["summary"]["net_sales"], 80)
        self.assertEqual(result["daily"][0]["net_sales"], 80)
        self.assertEqual(result["payments"], [dict(method="Cash", amount=50)])
        self.assertEqual(result["reporting_pharmacies"], 2)
        self.assertEqual(result["unavailable_pharmacies"], 1)

    def test_empty_network_is_explicit(self):
        result = aggregate_reports([])
        self.assertEqual(result["reporting_pharmacies"], 0)
        self.assertEqual(result["daily"], [])


if __name__ == "__main__":
    unittest.main()
