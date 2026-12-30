import unittest

from pharmacy_bd.mobile.rules import check_medicine, number, validate_lines


class MobileRulesTest(unittest.TestCase):
    def test_reject_nonfinite_and_negative_money(self):
        for value in ("NaN", "Infinity", -1, None):
            with self.assertRaises(ValueError):
                number(value, "Payment")

    def test_reject_empty_or_invalid_cart(self):
        for lines in ([], [{"item_code": "A", "qty": 0}],
                      [{"item_code": "A", "qty": 1, "discount_percentage": 101}]):
            with self.assertRaises(ValueError):
                validate_lines(lines)

    def test_rx_requires_real_pharmacist(self):
        for category in ("prescription", "antibiotic", "controlled", "unknown"):
            with self.assertRaises(ValueError):
                check_medicine(category, 1, 10, False, "", "")
        check_medicine("otc", 1, 0, False, "", "")
        check_medicine("prescription", 1, 0, True, "", "")

    def test_controlled_requires_details_and_aggregate_limit(self):
        for qty, patient, doctor in ((1, "", "Dr"), (1, "Patient", ""), (11, "Patient", "Dr")):
            with self.assertRaises(ValueError):
                check_medicine("controlled", qty, 10, True, patient, doctor)
        check_medicine("controlled", 10, 10, True, "Patient", "Dr")


if __name__ == "__main__":
    unittest.main()
