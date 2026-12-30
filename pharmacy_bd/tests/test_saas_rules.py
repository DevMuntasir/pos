import unittest
from datetime import date
from pharmacy_bd.saas.rules import site_name, subscription_state, money

class TenantRules(unittest.TestCase):
    def test_domain(self):
        self.assertEqual(site_name("green-pharmacy", "example.com"), "green-pharmacy.example.com")
        self.assertEqual(site_name("pharmacy-1", "localhost"), "pharmacy-1.localhost")

    def test_rejects_reserved_names_and_paths(self):
        for slug in ["admin", "central", "../bad", "shop;id", "Shop", "-shop", "shop-", "a", "a" * 41, "shop.example.com", "shop\n"]:
            with self.subTest(slug=slug), self.assertRaises(ValueError):
                site_name(slug, "localhost")

    def test_rejects_invalid_domain(self):
        for domain in ["https://example.com", "../sites", "example.com:8000", "example.com/", "example.com\n"]:
            with self.subTest(domain=domain), self.assertRaises(ValueError):
                site_name("shop-one", domain)

    def test_paid_through_is_inclusive(self):
        self.assertEqual(subscription_state("2026-12-29", 7, date(2026,12,29)), "Active")

    def test_grace_period_boundaries(self):
        self.assertEqual(subscription_state("2026-12-29", 7, date(2026,12,30)), "Past Due")
        self.assertEqual(subscription_state("2026-12-29", 7, date(2027,1,5)), "Past Due")
        self.assertEqual(subscription_state("2026-12-29", 7, date(2027,1,6)), "Suspended")

    def test_money_is_exact(self):
        from decimal import Decimal
        self.assertEqual(money("1500.25") * 3, Decimal("4500.75"))
        self.assertEqual(money(0), Decimal("0.00"))

    def test_money_rejects_unsafe_values(self):
        for value in ["NaN", "Infinity", "-1", "1.005", "not money", None, "1000000001"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                money(value)

    def test_zero_grace_suspends_next_day(self):
        self.assertEqual(subscription_state(date(2026,12,29), 0, date(2026,12,30)), "Suspended")

if __name__ == "__main__":
    unittest.main()
