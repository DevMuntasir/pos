#!/usr/bin/env bash
# Runs INSIDE the `frappe` container (see ../compose.yml):
#   docker compose exec frappe bash scripts/setup-bench.sh
# Idempotent: re-running skips steps that are already done.
set -euo pipefail

cd /workspace/trial
set -a; source .env; set +a

FRAPPE_BRANCH=version-16
ERPNEXT_BRANCH=version-16
POSAWESOME_REPO=https://github.com/defendicon/POS-Awesome-V15
POSAWESOME_REF=15.37.0
CENTRAL_SITE=central.localhost
PHARMACY_SITES=(pharmacy-a.localhost pharmacy-b.localhost)

step() { printf '\n==> %s\n' "$*"; }

# Slow links: long timeouts and few parallel downloads, or yarn aborts with TLS errors.
yarn config set network-timeout 600000 -g >/dev/null
yarn config set network-concurrency 4 -g >/dev/null
# POS Awesome lists Electron as a dev dependency; the server never needs its ~100 MB binary.
export ELECTRON_SKIP_BINARY_DOWNLOAD=1

if [ ! -d frappe-bench/apps/frappe ]; then
  step "bench init (frappe $FRAPPE_BRANCH)"
  PY=$(ls -d ~/.pyenv/versions/3.14* 2>/dev/null | sort -V | tail -1)/bin/python
  bench init --ignore-exist --skip-assets --skip-redis-config-generation --frappe-branch "$FRAPPE_BRANCH" --python "$PY" frappe-bench
fi
cd frappe-bench

# Resume a bench whose init stopped during the frappe yarn install.
[ -f apps/frappe/node_modules/.yarn-integrity ] || { step "yarn install (frappe)"; (cd apps/frappe && yarn install --frozen-lockfile); }

step "point bench at the compose services"
bench set-config -g db_host mariadb
bench set-config -g redis_cache redis://redis-cache:6379
bench set-config -g redis_queue redis://redis-queue:6379
bench set-config -g redis_socketio redis://redis-queue:6379
bench set-config -gp developer_mode 1

[ -d apps/erpnext ] || { step "get erpnext"; bench get-app --skip-assets --branch "$ERPNEXT_BRANCH" erpnext; }
[ -d apps/posawesome ] || { step "get POS Awesome $POSAWESOME_REF"; bench get-app --skip-assets --branch "$POSAWESOME_REF" "$POSAWESOME_REPO"; }

if [ ! -e apps/pharmacy_bd ]; then
  step "link pharmacy_bd from /workspace/pharmacy_bd"
  ln -s /workspace/pharmacy_bd apps/pharmacy_bd
  ./env/bin/pip install -e apps/pharmacy_bd
  [ -z "$(tail -c1 sites/apps.txt)" ] || echo >> sites/apps.txt   # file may lack a final newline
  grep -qx pharmacy_bd sites/apps.txt || echo pharmacy_bd >> sites/apps.txt
fi

new_site() {
  local site=$1; shift
  if [ ! -d "sites/$site" ]; then
    step "new site $site"
    bench new-site "$site" --db-root-password "$DB_ROOT_PASSWORD" --admin-password "$ADMIN_PASSWORD" --mariadb-user-host-login-scope='%'
  fi
  for app in "$@"; do
    bench --site "$site" list-apps | grep -q "^$app" || { step "install $app on $site"; bench --site "$site" install-app "$app"; }
  done
}

new_site "$CENTRAL_SITE" erpnext pharmacy_bd
for s in "${PHARMACY_SITES[@]}"; do new_site "$s" erpnext posawesome pharmacy_bd; done

# Setup wizard without clicking: company, BDT, Asia/Dhaka, July–June fiscal year (skipped if done).
complete_setup() {
  step "setup wizard on $1 ($2)"
  bench --site "$1" execute pharmacy_bd.setup.site.complete_setup \
    --kwargs "{\"company_name\": \"$2\", \"company_abbr\": \"$3\"}"
}
complete_setup "$CENTRAL_SITE" "Prescriptoo Central" PC
complete_setup pharmacy-a.localhost "Pharmacy A" PHA
complete_setup pharmacy-b.localhost "Pharmacy B" PHB

step "build assets"
bench build

bash /workspace/trial/scripts/enable-saas.sh

step "done. Start with: docker compose exec frappe bash -lc 'cd frappe-bench && bench start'"
