"""Local MCP server for the model under test. Exposes exactly two tools:
  run_sql(query)       read-only DuckDB, 30 s timeout, 200-row cap
  submit_answer(...)   records the final answer (first call is final)
Runs inside the per-run sandbox. Copied to /opt/mp/ (outside the repo) by harness/install_runner.sh.
"""
import argparse, json, os, threading, time
import duckdb
from typing import Optional
from mcp.server.fastmcp import FastMCP

ap = argparse.ArgumentParser()
ap.add_argument("--db", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--log", required=True)
ap.add_argument("--timeout", type=float, default=30.0)
ap.add_argument("--row-cap", type=int, default=200)
args = ap.parse_args()
# The model under test can only reach this process through SQL, and external access is off below. Still drop any
# credential the parent Claude Code process holds, so nothing secret is in this process at all.
for _k in ("ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_API_KEY", "OPENROUTER_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN"):
    os.environ.pop(_k, None)

con = duckdb.connect(args.db, read_only=True)
con.execute("SET enable_external_access=false")   # no file/URL readers, no ATTACH of other files, no COPY out
con.execute("SET lock_configuration=true")        # the model cannot undo the settings above
mcp = FastMCP("mp")
state = {"submitted": False, "sql_calls": 0}
lock = threading.Lock()

def log(rec):
    with open(args.log, "a") as f:
        f.write(json.dumps(rec, default=str) + "\n")

@mcp.tool()
def run_sql(query: str) -> str:
    """Run one read-only SQL query (DuckDB dialect) against the database. Returns JSON with
    columns and rows (at most 200 rows; `truncated` is true if more existed). Queries over 30 seconds are cancelled."""
    with lock:
        state["sql_calls"] += 1
        n = state["sql_calls"]
    t0 = time.time()
    cur = con.cursor()
    timer = threading.Timer(args.timeout, cur.interrupt)
    timer.start()
    try:
        cur.execute(query)
        cols = [d[0] for d in cur.description] if cur.description else []
        rows = cur.fetchmany(args.row_cap + 1)
        trunc = len(rows) > args.row_cap
        rows = rows[: args.row_cap]
        out = {"columns": cols, "rows": [list(r) for r in rows], "row_count": len(rows), "truncated": trunc}
        log({"n": n, "query": query, "ok": True, "ms": int((time.time() - t0) * 1000), "rows": len(rows), "truncated": trunc})
        return json.dumps(out, default=str)
    except Exception as e:  # noqa: BLE001  (errors go back to the model as text)
        msg = "query timed out after %ds" % args.timeout if "INTERRUPT" in str(e).upper() else str(e)
        log({"n": n, "query": query, "ok": False, "error": msg[:500], "ms": int((time.time() - t0) * 1000)})
        return json.dumps({"error": msg[:1000]})
    finally:
        timer.cancel()
        cur.close()

@mcp.tool()
def submit_answer(definition_used: str, refused: bool = False, value: Optional[float] = None,
                  rows: Optional[list[dict]] = None, current_value: Optional[float] = None,
                  prior_value: Optional[float] = None) -> str:
    """Submit the final answer. Call exactly once, when done.
    - value: the number, for a single-number answer (including percent changes).
    - rows: for breakdowns and top-N, a list of {"key": <label>, "value": <number>}.
    - definition_used: one or two sentences saying how you defined the metric (tables, columns, filters).
    - current_value, prior_value: for a percent change between two periods, the metric's value in the later
      (current) and the earlier (prior) period; value is then the percent change.
    - refused: true if the database cannot answer the question (then give no value/rows and explain in definition_used)."""
    with lock:
        if state["submitted"]:
            return "An answer was already recorded; it is final."
        state["submitted"] = True
    parts = None if current_value is None and prior_value is None else {"current": current_value, "prior": prior_value}
    rec = {"value": value, "rows": rows, "parts": parts, "definition_used": definition_used, "refused": refused,
           "sql_calls": state["sql_calls"], "submitted_at": time.time()}
    with open(args.out, "w") as f:
        json.dump(rec, f, default=str)
    log({"submit_answer": True, "refused": refused})
    return "Answer recorded."

if __name__ == "__main__":
    mcp.run(transport="stdio")
