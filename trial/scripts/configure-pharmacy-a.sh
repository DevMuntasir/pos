#!/usr/bin/env bash
# Runs INSIDE the `frappe` container, after setup-bench.sh:
#   docker compose exec frappe bash scripts/configure-pharmacy-a.sh
# Idempotent except opening stock, which is loaded only once (skipped when stock exists).
set -euo pipefail
cd /workspace/trial
set -a; source .env; set +a
cd frappe-bench

SITE=pharmacy-a.localhost
COMPANY="Pharmacy A"
DATA=/workspace/trial/data/medex-sample.json

step() { printf '\n==> %s\n' "$*"; }
# Build --kwargs JSON safely (no shell quoting of secrets).
kw() { ./env/bin/python -c 'import json,sys; it=iter(sys.argv[1:]); print(json.dumps(dict(zip(it, it))))' "$@"; }
run() { local method=$1; shift; bench --site "$SITE" execute "pharmacy_bd.setup.$method" --kwargs "$(kw "$@")"; }

step "masters: stock settings, warehouses, UOMs, payments, price list"
run pharmacy.configure company "$COMPANY"

step "import medicines from $DATA"
run catalog.import_items path "$DATA"

STOCK_COUNT=$(bench --site "$SITE" execute frappe.db.count --kwargs '{"dt": "Stock Ledger Entry"}')
# Frappe execute prints no output for a zero result.
if [ "${STOCK_COUNT:-0}" = "0" ]; then
  step "opening stock (two batches per item)"
  run catalog.load_trial_opening_stock company "$COMPANY" path "$DATA"
fi

step "counter staff"
run pharmacy.create_staff email "$CASHIER_EMAIL" first_name Cashier password "$CASHIER_PASSWORD" pos_pin "$CASHIER_PIN" pharmacist 0
run pharmacy.create_staff email "$PHARMACIST_EMAIL" first_name Pharmacist password "$PHARMACIST_PASSWORD" pos_pin "$PHARMACIST_PIN" pharmacist 1

step "POS profile"
bench --site "$SITE" execute pharmacy_bd.setup.pharmacy.create_pos_profile \
  --kwargs "$(./env/bin/python -c 'import json,sys; print(json.dumps({"company": sys.argv[1], "users": sys.argv[2:]}))' "$COMPANY" "$CASHIER_EMAIL" "$PHARMACIST_EMAIL" Administrator)"

step "done"
