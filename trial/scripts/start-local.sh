#!/usr/bin/env bash
set -euo pipefail
cd /workspace/trial/frappe-bench
# Assets are already built; avoid unrelated frontend watchers during a local trial.
grep -v '^watch:' Procfile > Procfile.local
exec bench start --procfile Procfile.local > /workspace/trial/bench-start.log 2>&1
