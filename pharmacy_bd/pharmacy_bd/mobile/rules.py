"""Pure input validation shared by the mobile endpoints and tests."""
import math


def number(value, label, minimum=0, maximum=1_000_000):
    try:
        result = float(value)
    except (ValueError, TypeError):
        raise ValueError(f"{label} must be a number") from None
    if not math.isfinite(result) or not minimum <= result <= maximum:
        raise ValueError(f"{label} must be between {minimum} and {maximum}")
    return result


def validate_lines(lines):
    if not isinstance(lines, list) or not 1 <= len(lines) <= 200:
        raise ValueError("Add between 1 and 200 invoice lines")
    for line in lines:
        if not isinstance(line, dict) or not line.get("item_code"):
            raise ValueError("Each line needs an item code")
        number(line.get("qty"), "Quantity", minimum=0.001)
        number(line.get("discount_percentage", 0), "Discount", maximum=100)


def check_medicine(category, qty, maximum, verified, patient, doctor):
    if category not in {"otc", "prescription", "antibiotic", "controlled"}:
        raise ValueError("Classify this medicine before selling it")
    if category != "otc" and not verified:
        raise ValueError("A logged-in pharmacist must verify this prescription")
    if category == "controlled":
        if not patient or not doctor:
            raise ValueError("Controlled medicines require patient and doctor details")
        if maximum and qty > maximum:
            raise ValueError("Controlled medicine quantity exceeds the permitted limit")
