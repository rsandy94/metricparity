"""Generate TPC-DS SF1 into a DuckDB file.

Usage: python data/generate_tpcds.py <extension_file> <out.duckdb>
The extension file is downloaded manually (INSTALL tpcds fails through the proxy);
see CHANGELOG.md. dsdgen in DuckDB is deterministic for a given version and sf.
"""
import sys, duckdb
ext, out = sys.argv[1], sys.argv[2]
SF = 1
con = duckdb.connect(out)
con.execute(f"INSTALL '{ext}'")
con.execute("LOAD tpcds")
con.execute(f"CALL dsdgen(sf={SF})")
print("duckdb", duckdb.__version__, "sf", SF)
for (t,) in con.execute("select table_name from information_schema.tables order by 1").fetchall():
    print(t, con.execute(f"select count(*) from {t}").fetchone()[0])
con.close()
