#!/usr/bin/env bash
# Inside the local trial container. Production configuration is documented in docs/saas-operations.md.
set -euo pipefail
cd /workspace/trial/frappe-bench
bench --site central.localhost set-config saas_central 1
bench --site central.localhost set-config saas_tenant_domain localhost
bench --site central.localhost set-config saas_url_scheme http
bench --site central.localhost set-config saas_public_port 8000
bench set-config -g webserver_host http://127.0.0.1
bench set-config -gp webserver_port 8000
bench --site central.localhost execute pharmacy_bd.saas.install.install
bench --site central.localhost execute frappe.core.doctype.scheduled_job_type.scheduled_job_type.sync_jobs
bench --site central.localhost enable-scheduler
bench --site central.localhost clear-cache
printf 'Central portal: http://central.localhost:8000/saas\n'
