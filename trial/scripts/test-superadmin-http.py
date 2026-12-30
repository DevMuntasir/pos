"""Authenticated HTTP and access-isolation checks for the local superadmin panel."""
import json
from pathlib import Path
import re
import requests
from dotenv import dotenv_values

base = "http://127.0.0.1:8000"
password = dotenv_values("/workspace/trial/.env")["ADMIN_PASSWORD"]
session = requests.Session()
session.headers["Host"] = "central.localhost:8000"
assert session.post(base+"/api/method/login", data=dict(usr="Administrator", pwd=password)).status_code == 200
page = session.get(base+"/saas")
assert page.status_code == 200 and "PHARMACY NETWORK" in page.text
token = json.loads(re.search(r"const csrf = (.*?);", page.text).group(1))
session.headers["X-Frappe-CSRF-Token"] = token
for asset in ("css/saas-console.css", "js/saas-console.js"):
    assert session.get(base+"/assets/pharmacy_bd/"+asset).status_code == 200


def call(method, values=None, status=200):
    result = session.post(base+"/api/method/pharmacy_bd.saas.reporting."+method, json=values or {})
    assert result.status_code == status, (method, result.status_code)
    return result.json().get("message")


report = call("overview", dict(start_date="2026-12-01", end_date="2026-12-31", refresh=1))
assert report["reporting_pharmacies"] >= 4 and report["unavailable_pharmacies"] == 0
assert report["summary"]["stocked_skus"] == 482
pharmacy_a = next(r for r in report["pharmacies"] if r["site_name"] == "pharmacy-a.localhost")
assert pharmacy_a["reporting_only"] is True
assert "password" not in json.dumps(report).lower() and "provision_token" not in json.dumps(report)
stock = call("network_report", dict(kind="stock", page_size=25))
assert stock["total"] == 482 and len(stock["rows"]) == 25
next_page = call("network_report", dict(kind="stock", page_size=25, page=2))
assert not {(r["tenant"],r["item_code"],r["warehouse"]) for r in stock["rows"]} & {
    (r["tenant"],r["item_code"],r["warehouse"]) for r in next_page["rows"]}
call("overview", dict(start_date="2026-12-31", end_date="2026-12-01"), status=417)
call("overview", dict(currency="BDT' OR 1=1"), status=417)
call("network_report", dict(kind="stock", tenant=pharmacy_a["tenant"], search="%' OR 1=1 --"))
call("invoice_detail", dict(tenant=pharmacy_a["tenant"], invoice="fake", source="User"), status=417)
print("PASS: live overview, reporting coverage, stock, pagination, input validation and credential redaction", flush=True)

# Even a pharmacy Administrator may not use central reporting APIs.
pharmacy = requests.Session()
pharmacy.headers["Host"] = "pharmacy-a.localhost:8000"
assert pharmacy.post(base+"/api/method/login", data=dict(usr="Administrator", pwd=password)).status_code == 200
for method in ("overview", "network_report", "tenant_report", "invoice_detail"):
    path = "/api/method/pharmacy_bd.saas.reporting."+method
    params = dict(tenant=pharmacy_a["tenant"], invoice="fake") if method=="invoice_detail" else dict(tenant=pharmacy_a["tenant"]) if method=="tenant_report" else {}
    assert pharmacy.get(base+path, params=params).status_code == 403, method
    assert requests.get(base+path, headers={"Host":"central.localhost"}, params=params).status_code == 403, method
print("PASS: anonymous users and pharmacy administrators cannot read central reports", flush=True)

# Monitoring connections must not silently acquire subscription controls.
result = session.post(base+"/api/method/pharmacy_bd.saas.api.tenant_action", json=dict(tenant=pharmacy_a["tenant"],action="suspend"))
assert result.status_code == 417
assert requests.get(base+"/login", headers={"Host":"pharmacy-a.localhost"}).status_code == 200
print("PASS: monitoring preserves existing pharmacy access", flush=True)
