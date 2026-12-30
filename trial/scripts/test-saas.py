"""HTTP smoke checks against the running local bench; --provision creates a retained demo tenant."""
import argparse
import json
import time
from pathlib import Path
import requests
from dotenv import dotenv_values

parser = argparse.ArgumentParser()
parser.add_argument("--provision", action="store_true")
parser.add_argument("--lifecycle", action="store_true")
args = parser.parse_args()
settings = dotenv_values(Path("/workspace/trial/.env"))
base = "http://127.0.0.1:8000"
s = requests.Session()
s.headers["Host"] = "central.localhost:8000"
r = s.post(base + "/api/method/login", data={"usr": "Administrator", "pwd": settings["ADMIN_PASSWORD"]})
r.raise_for_status()
# Read the portal's embedded CSRF token, which is independent of boot/desk permissions.
r = s.get(base + "/saas")
r.raise_for_status()
import re
match = re.search(r"const csrf = (.*?);", r.text)
assert match, "Portal did not render"
import subprocess
script = re.search(r"<script>\s*(\(\(\) =>.*?)</script>", r.text, re.S).group(1)
syntax = subprocess.run(["node", "--check"], input=script, text=True, capture_output=True)
assert syntax.returncode == 0, syntax.stderr
s.headers["X-Frappe-CSRF-Token"] = json.loads(match.group(1))

def call(method, data=None, status=200):
    response = s.post(base + "/api/method/pharmacy_bd.saas.api." + method, json=data or {})
    assert response.status_code == status, (method, response.status_code, response.text[:500])
    return response.json().get("message")

state = call("dashboard")
assert state["domain"] == "localhost"
assert any(p["name"] == "Starter" for p in state["plans"])
# Anonymous access and access from a pharmacy site must both fail.
r = requests.get(base + "/api/method/pharmacy_bd.saas.api.dashboard", headers={"Host": "central.localhost"})
assert r.status_code in (403, 401), r.status_code
r = requests.get(base + "/api/method/pharmacy_bd.saas.api.dashboard", headers={"Host": "pharmacy-a.localhost"})
assert r.status_code in (403, 401), r.status_code
payload = dict(pharmacy_name="Invalid", subdomain="../bad", owner_name="Owner", owner_email="owner@example.test", company_abbr="BAD", plan="Starter")
call("create_tenant", payload, status=417)
call("save_plan", dict(plan_name="Invalid", monthly_price=-1), status=417)
# GET is never permitted for a mutation.
r = s.get(base + "/api/method/pharmacy_bd.saas.api.create_tenant", params=payload)
assert r.status_code == 403, r.status_code
untrusted = requests.Session()
untrusted.headers["Host"] = "central.localhost:8000"
untrusted.cookies.update(s.cookies)
r = untrusted.post(base + "/api/method/pharmacy_bd.saas.api.save_plan", json={"plan_name": "CSRF-Rejected", "monthly_price": 1})
assert r.status_code in (400, 403), "Mutation without a CSRF token was accepted"
print("PASS: portal JavaScript, central-only access, anonymous rejection, hostname and pricing validation, POST and CSRF protection", flush=True)
if args.provision or args.lifecycle:
    call("save_plan", dict(plan_name="Pilot", monthly_price=1500, trial_days=14, grace_days=7, description="Local pilot plan; adjust pricing before selling."))
    state = call("dashboard")
    existing = next((t for t in state["tenants"] if t["site_name"] == "saas-demo.localhost"), None)
    if existing:
        tenant = existing["name"]
        if existing["status"] == "Failed":
            call("tenant_action", dict(tenant=tenant, action="retry"))
        elif existing["status"] == "Suspended" and args.lifecycle:
            call("tenant_action", dict(tenant=tenant, action="reactivate"))
    else:
        tenant = call("create_tenant", dict(pharmacy_name="SaaS Demo Pharmacy", subdomain="saas-demo", owner_name="Demo Owner", owner_email="owner@saas-demo.test", company_abbr="SDP", plan="Pilot"))
    print("Demo provisioning queued; polling for completion", flush=True)
    for _ in range(180):
        state = call("dashboard")
        doc = next(t for t in state["tenants"] if t["name"] == tenant)
        jobs = [j for j in state["jobs"] if j["tenant"] == tenant]
        if jobs and jobs[0]["status"] in ("Completed", "Failed"):
            print(json.dumps(dict(tenant=doc, latest_job=jobs[0]), default=str), flush=True)
            assert doc["status"] in ("Active", "Past Due"), "Provisioning did not complete"
            break
        time.sleep(5)
    else:
        raise AssertionError("Provisioning timed out")
    r = requests.get(base + "/login", headers={"Host": "saas-demo.localhost"})
    assert r.status_code == 200, r.status_code
    print("PASS: demo tenant provisioning and login page", flush=True)
    if args.lifecycle:
        def wait_job(name, expected="Completed"):
            for _ in range(120):
                state = call("dashboard")
                job = next((j for j in state["jobs"] if j["name"] == name), None)
                if job and job["status"] in ("Completed", "Failed"):
                    if expected:
                        assert job["status"] == expected, job
                    return job
                time.sleep(2)
            raise AssertionError("Operation did not finish")

        def wait_idle():
            for _ in range(120):
                state = call("dashboard")
                if not any(j["tenant"] == tenant and j["status"] in ("Queued", "Running") for j in state["jobs"]):
                    return
                time.sleep(2)
            raise AssertionError("Tenant still has pending operations")

        import secrets
        reference = "DEMO-TEST-" + secrets.token_hex(8)
        call("record_payment", dict(tenant=tenant, reference=reference, months=1, amount="1499"), status=417)
        paid = call("record_payment", dict(tenant=tenant, reference=reference, months=1, amount="1500"))
        assert paid["amount"] == 1500
        wait_idle()
        call("record_payment", dict(tenant=tenant, reference=reference, months=1, amount="1500"), status=417)
        print("PASS: exact-price renewal and duplicate payment rejection (demo ledger only)", flush=True)
        wait_job(call("tenant_action", dict(tenant=tenant, action="suspend")))
        for path in ("/login", "/api/method/frappe.auth.get_logged_user"):
            r = requests.get(base + path, headers={"Host": "saas-demo.localhost"})
            assert r.status_code == 403, (path, r.status_code)
        assert requests.get(base + "/login", headers={"Host": "pharmacy-a.localhost"}).status_code == 200
        wait_job(call("tenant_action", dict(tenant=tenant, action="reactivate")))
        assert requests.get(base + "/login", headers={"Host": "saas-demo.localhost"}).status_code == 200
        print("PASS: suspension blocks pages and APIs, other pharmacies stay available, reactivation restores access", flush=True)
        config = Path("/workspace/trial/frappe-bench/sites/saas-demo.localhost/site_config.json")
        original = config.read_text()
        try:
            values = json.loads(original)
            values["saas_subscription_end"] = "2000-01-01"
            temporary = config.with_suffix(".expiry-test.tmp")
            temporary.write_text(json.dumps(values))
            temporary.replace(config)
            assert requests.get(base + "/login", headers={"Host": "saas-demo.localhost"}).status_code == 403
        finally:
            temporary = config.with_suffix(".expiry-test.tmp")
            temporary.write_text(original)
            temporary.replace(config)
        print("PASS: expired subscription is blocked independently of the scheduler", flush=True)
        wait_job(call("tenant_action", dict(tenant=tenant, action="backup")))
        backups = list(config.parent.glob("private/backups/*database.sql.gz"))
        assert backups, "Database backup was not created"
        print("PASS: full tenant backup created", flush=True)
        invitation = wait_job(call("tenant_action", dict(tenant=tenant, action="invite")), expected=None)
        state = call("dashboard")
        doc = next(t for t in state["tenants"] if t["name"] == tenant)
        assert doc["status"] == "Active"
        assert doc["invitation_status"] in ("Queued", "Failed")
        if invitation["status"] == "Failed":
            assert "outgoing email" in doc["invitation_error"]
        print("PASS: invitation status is tracked separately from pharmacy availability", flush=True)
