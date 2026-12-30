# Running this Windows setup

Start Docker Desktop, then run `powershell -ExecutionPolicy Bypass -File .\run-project.ps1` from the project root.

- Pharmacy A: http://pharmacy-a.localhost:8000
- POS: http://pharmacy-a.localhost:8000/app/posapp
- Login as `Administrator` with `ADMIN_PASSWORD` from `.env`, or use the cashier/pharmacist credentials there.
- Stop from `trial/` with `docker compose stop`.

`compose.override.yml` stores the active bench, site files and generated assets in the Docker volume `pharmacy-erp-trial_bench-data` for Windows performance. The source app remains linked to `../pharmacy_bd`. The partial Windows `frappe-bench/` folder is inactive. Run bench commands and backups inside the container. Do not delete the Docker volumes if you need the site data.

The local launcher uses built assets without the development watcher. After frontend changes, run the relevant build inside the container. Server output is in `bench-start.log`.

## Central SaaS portal

Open http://central.localhost:8000/saas to create pharmacy tenants and manage plans, payments and subscriptions. See [SaaS operations](../docs/saas-operations.md) for installation, production requirements and testing.
