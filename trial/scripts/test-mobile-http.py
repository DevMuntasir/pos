"""Authenticated read-only HTTP smoke test. Never print credentials or session tokens."""
import http.cookiejar
import json
from pathlib import Path
import urllib.request

values = {}
for line in Path("/workspace/trial/.env").read_text().splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip("\"'")

base = "http://pharmacy-a.localhost:8000"
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def call(path, data=None, csrf=None):
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    if csrf:
        headers["X-Frappe-CSRF-Token"] = csrf
    request = urllib.request.Request(base + path,
        data=json.dumps(data).encode() if data is not None else None, headers=headers)
    with opener.open(request, timeout=45) as response:
        return json.load(response)["message"]


call("/api/method/login", {"usr": "Administrator", "pwd": values["ADMIN_PASSWORD"]})
config = call("/api/method/pharmacy_bd.mobile.api.bootstrap")
assert config["csrf_token"]
assert config["profiles"]
profile = config["profiles"][0]["name"]
from urllib.parse import urlencode
catalog = call("/api/method/pharmacy_bd.mobile.api.catalog?" + urlencode({"profile": profile}))
assert "items" in catalog
if catalog["items"]:
    item = call("/api/method/pharmacy_bd.mobile.api.scan_item?" + urlencode({"profile": profile, "barcode": catalog["items"][0]["item_code"]}))
    assert item["item_code"] == catalog["items"][0]["item_code"]
call("/api/method/logout", {}, config["csrf_token"])
print(json.dumps({"login": "ok", "csrf": "ok", "bootstrap": "ok", "catalog_count": len(catalog["items"]), "logout": "ok"}))
