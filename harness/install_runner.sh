#!/bin/bash
# One-time setup of the runner toolchain outside the repo (so the sandbox can hide the repo).
set -euo pipefail
R="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p /opt/mp /srv/mp_runs
[ -d /opt/mp/venv ] || python3 -m venv /opt/mp/venv
/opt/mp/venv/bin/pip install -q -r "$R/harness/runner-requirements.lock.txt"
cp "$R/harness/mcp_server.py" /opt/mp/mcp_server.py
cp "$R/harness/sandbox.sh" /opt/mp/sandbox.sh && chmod 755 /opt/mp/sandbox.sh
cp "${CA_BUNDLE:-/root/.ccr/ca-bundle.crt}" /opt/mp/ca-bundle.crt
# trimmed DB (12 tables) the model may query; root-owned, read-only; runs hard-link it
rm -f /opt/mp/tpcds_pilot.duckdb
"$R/.venv/bin/python" "$R/harness/build_run_db.py" "${MP_SRC_DB:-$R/data/tpcds_sf1.duckdb}" /opt/mp/tpcds_pilot.duckdb
chmod 444 /opt/mp/tpcds_pilot.duckdb; chmod -R a+rX /opt/mp; chmod 755 /srv/mp_runs
