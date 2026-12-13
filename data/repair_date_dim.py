"""Repair the TPC-DS date_dim quarter labels (approved design change; see CHANGELOG 2026-12-13 'Run 2').

dsdgen labels the first day of quarters 2-4 with the previous quarter in d_qoy and d_quarter_name (450 rows at SF1).
This writes a COPY of the database with those two columns recomputed from d_date. Nothing else is touched.
The stock database is kept (pilot run 1 used it). Usage: python data/repair_date_dim.py <stock.duckdb> <repaired.duckdb>
"""
import shutil, sys, duckdb
src, dst = sys.argv[1], sys.argv[2]
shutil.copyfile(src, dst)
con = duckdb.connect(dst)
bad_before = con.execute("select count(*) from date_dim where d_qoy<>quarter(d_date) or d_quarter_name<>cast(year(d_date) as varchar)||'Q'||cast(quarter(d_date) as varchar)").fetchone()[0]
con.execute("UPDATE date_dim SET d_qoy = quarter(d_date), d_quarter_name = cast(year(d_date) as varchar) || 'Q' || cast(quarter(d_date) as varchar)")
bad_after = con.execute("select count(*) from date_dim where d_qoy<>quarter(d_date) or d_quarter_name<>cast(year(d_date) as varchar)||'Q'||cast(quarter(d_date) as varchar)").fetchone()[0]
con.execute("CHECKPOINT"); con.close()
print(f"rows with wrong quarter labels: before {bad_before}, after {bad_after}")
assert bad_after == 0
