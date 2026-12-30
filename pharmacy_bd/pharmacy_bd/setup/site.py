"""Provisioning helpers for a new pharmacy site.

Run from the bench, for example:

    bench --site pharmacy-a.localhost execute pharmacy_bd.setup.site.complete_setup \
        --kwargs '{"company_name": "Pharmacy A", "company_abbr": "PHA"}'
"""

import frappe
from frappe.utils import getdate, today

COUNTRY = "Bangladesh"
CURRENCY = "BDT"
TIMEZONE = "Asia/Dhaka"


def bd_fiscal_year(on_date=None) -> tuple[str, str]:
	"""Bangladesh fiscal year runs 1 July to 30 June."""
	d = getdate(on_date or today())
	start_year = d.year if d.month >= 7 else d.year - 1
	return f"{start_year}-07-01", f"{start_year + 1}-06-30"


def complete_setup(company_name: str, company_abbr: str, language: str = "English") -> str:
	"""Finish the setup wizard non-interactively. Does nothing if setup is already complete."""
	if frappe.is_setup_complete():
		return "already complete"

	from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

	fy_start, fy_end = bd_fiscal_year()
	result = setup_complete(
		{
			"language": language,
			"country": COUNTRY,
			"timezone": TIMEZONE,
			"currency": CURRENCY,
			"company_name": company_name,
			"company_abbr": company_abbr,
			"chart_of_accounts": "Standard",
			"fy_start_date": fy_start,
			"fy_end_date": fy_end,
			"setup_demo": 0,
		}
	)
	frappe.db.commit()
	return str(result)
