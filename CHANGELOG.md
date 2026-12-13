# Changelog

All design changes, fixes and drops are logged here (brief section 3, 4.3, 8).

## 2026-12-13 — Setup
- Python 3.13.18; DuckDB 2.0.1 (pinned in `requirements.lock.txt`).
- **tpcds extension install deviation (approved by Sandeep):** `INSTALL tpcds` fails through the
  environment proxy. The extension was instead downloaded with curl from
  `https://extensions.duckdb.org/v2.0.1/linux_amd64/tpcds.duckdb_extension.gz`, gunzipped, and
  installed from the local file (`INSTALL '<path>'`). SHA-256 of the unzipped file:
  `dfbad88e0d557e03e97014b0cd8284da6d1870e9b51ef3d8b597a81b3d4a8d6c`.
- TPC-DS SF1 generated with `CALL dsdgen(sf=1)` via `data/generate_tpcds.py`. No seed parameter is
  exposed by DuckDB's dsdgen; output is deterministic for a given DuckDB version and sf. Row counts
  match the standard SF1 sizes (e.g. store_sales 2,880,404; catalog_sales 1,441,548; web_sales 719,384).
- Raw data (`data/*.duckdb`) is git-ignored; only generation scripts are committed.
