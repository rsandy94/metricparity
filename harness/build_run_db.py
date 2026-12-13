"""Build the database the model under test can query: only the 12 tables described in the DDL,
copied from the full TPC-DS file. Written once to /opt/mp (root-owned, mode 444); each run gets a hard link."""
import sys, duckdb
sys.path.insert(0, "data")
from make_ddl import TABLES
src, dst = sys.argv[1], sys.argv[2]
con = duckdb.connect(dst)
con.execute(f"ATTACH '{src}' AS s (READ_ONLY)")
for t in TABLES:
    con.execute(f"CREATE TABLE {t} AS SELECT * FROM s.{t}")
con.execute("DETACH s"); con.execute("CHECKPOINT"); con.close()
print("built", dst, TABLES)
