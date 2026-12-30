"""Validation shared by portal and provisioning worker."""
import re
from datetime import date, timedelta

RESERVED = {"central", "admin", "www", "api", "mail", "localhost", "assets", "support"}

def site_name(slug, domain):
    if not isinstance(slug, str) or not re.fullmatch(r"[a-z][a-z0-9-]{1,38}[a-z0-9]", slug) or slug in RESERVED:
        raise ValueError("Use 3?40 lowercase letters, digits or hyphens; choose a non-reserved name.")
    if not re.fullmatch(r"[a-z0-9]+(?:[.-][a-z0-9]+)*", domain):
        raise ValueError("Invalid tenant domain")
    return f"{slug}.{domain}"

def subscription_state(end, grace, today=None):
    today = today or date.today()
    end = date.fromisoformat(str(end)) if isinstance(end, str) else end
    if today <= end:
        return "Active"
    return "Past Due" if today <= end + timedelta(days=int(grace)) else "Suspended"


def money(value):
    from decimal import Decimal, InvalidOperation
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or amount < 0 or amount > Decimal("1000000000"):
            raise ValueError("Amount must be between 0 and 1,000,000,000.")
        if amount != amount.quantize(Decimal("0.01")):
            raise ValueError("Amount must have at most two decimal places.")
        return amount.quantize(Decimal("0.01"))
    except (InvalidOperation, TypeError):
        raise ValueError("Enter a valid monetary amount.") from None
