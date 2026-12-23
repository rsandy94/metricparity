"""Run isolated Claude Code sessions (one per question x condition) and log everything.

Each run: fresh per-run folder -> `claude -p` (headless) inside /opt/mp/sandbox.sh (private mount+PID namespace,
repo/root/tmp hidden), built-in tools off, a strict MCP config exposing only run_sql and submit_answer.
Resumable: runs/runs.jsonl is append-only; finished run_ids are skipped on restart.
Usage: python harness/harness.py --grid main|drift|all [--ids q01,q02] [--conds C0,C1,C2,C2spec] [--drift-conds C2v2,C2specv2] [--reps 3] [--workers 2] [--limit N]
       [--model claude-sonnet-5-5] [--provider anthropic|openrouter] [--tag NAME] [--questions questions/pilot.jsonl] [--max-cost USD]

Providers:
  anthropic   (default) the outer session's own Claude sign-in, as in the pilot.
  openrouter  Claude Code talks to a local relay (harness/or_relay.py) that forwards to OpenRouter's Anthropic-compatible
              endpoint. Needs OPENROUTER_API_KEY in the outer environment; the key stays in the relay, outside the sandbox.
              --model is the OpenRouter model slug (e.g. deepseek/deepseek-v4.1-flash-1017); --or-only pins the serving
              host(s), e.g. --or-only deepseek, with fallbacks off. The relay writes both into every request, so no
              OpenRouter preset is needed. After each session the harness asks OpenRouter's generation endpoint which host
              served each model call and what it cost, and logs both (served_by, provider_cost_usd).
--tag keeps each model's runs apart: log runs/<tag>/runs.jsonl, transcripts runs/<tag>/transcripts, sql logs runs/<tag>/sql_logs.
--max-cost stops the grid once the logged cost in this log (provider cost for openrouter, Claude Code's list-price
              cost for anthropic) reaches the cap; rerun the same command after raising it to resume.
"""
import argparse, gzip, hashlib, json, os, shutil, subprocess, sys, threading, time, uuid, datetime as dt
import urllib.request, urllib.parse, urllib.error
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL = "claude-sonnet-5-5"
MAX_TURNS = 15
RUN_TIMEOUT_S = 900
MAX_ATTEMPTS = 2           # first try + one retry, only for harness failures
RUNS_DIR = "/srv/mp_runs"
OPT = "/opt/mp"
TOOLS = ["mcp__mp__run_sql", "mcp__mp__submit_answer"]
PROVIDER = "anthropic"
OPENROUTER_BASE = "https://openrouter.ai/api"
OPENROUTER_KEY_ENV = "OPENROUTER_API_KEY"
OR_ONLY = []               # OpenRouter host(s) allowed to serve; fallbacks always off
RELAY = None
OUT = f"{ROOT}/runs"       # per-tag output dir, set by configure()
QFILE = "questions/pilot.jsonl"

def configure(model=None, provider="anthropic", tag=None, or_only=None):
    """Set the model under test, its provider and the output folder. Used by harness.py and leak_test.py."""
    global MODEL, PROVIDER, OUT, OR_ONLY, RELAY
    if model: MODEL = model
    if provider not in ("anthropic", "openrouter"): raise ValueError(provider)
    if provider == "openrouter" and not os.environ.get(OPENROUTER_KEY_ENV):
        sys.exit(f"--provider openrouter needs {OPENROUTER_KEY_ENV} in the environment")
    PROVIDER = provider
    OR_ONLY = [h for h in (or_only or []) if h]
    if provider == "openrouter":
        if not OR_ONLY: sys.exit("--provider openrouter needs --or-only <host> (one host, fallbacks off)")
        from or_relay import Relay
        if RELAY: RELAY.close()
        RELAY = Relay(OPENROUTER_BASE, os.environ[OPENROUTER_KEY_ENV], MODEL, OR_ONLY)
    OUT = f"{ROOT}/runs/{tag}" if tag else f"{ROOT}/runs"
    return OUT

SYSTEM_PROMPT = """You are a data analyst answering a business question from a DuckDB database. Use the run_sql tool to query it and finish by calling submit_answer exactly once. You have at most 15 turns, so do not waste them.

Answer format:
- Numbers are plain numbers without units, currency symbols or thousands separators. Money is in dollars. Counts are whole numbers.
- Rates, shares and margins are in percent units (12.5 means 12.5%). A requested percent change is the relative change in percent versus the earlier period (8.3 means +8.3%). For a percent change, also give `current_value` and `prior_value`: the metric's value in the later and in the earlier period.
- For a single number, give `value`. For a breakdown or a top-N list, give `rows` as a list of {"key": <label>, "value": <number>}, sorted by value descending for top-N.
- Row labels: sales channels are store, catalog, web; quarters are written like 2002-Q3; warehouses are labelled by their warehouse key number; product categories use the category name in the item table.
- Do not round. Submit numbers exactly as your query returns them, at full precision.
- In `definition_used`, say in one or two sentences how you defined the metric (tables, columns, filters).
- If the data cannot answer the question, call submit_answer with refused=true, no value, and explain in `definition_used`."""

def sha(s): return hashlib.sha256(s.encode()).hexdigest()
def file_sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()
RUN_DB_SHA = None
QFILE_SHA = None
def read(p): return open(os.path.join(ROOT, p)).read()

def context(cond):
    ddl = read("harness/context/ddl.sql")
    parts = [("Database schema (DuckDB)", "sql", ddl)]
    if cond == "C1":   parts.append(("Metric glossary", "markdown", read("glossary/v1.md")))
    elif cond == "C2": parts.append(("Semantic layer contract", "yaml", read("contract/v1.yaml")))
    elif cond == "C2v2": parts.append(("Semantic layer contract", "yaml", read("contract/v2.yaml")))
    elif cond == "C2spec": parts.append(("Semantic layer contract", "yaml", read("contract/v1_spec.yaml")))      # contract without SQL
    elif cond == "C2specv2": parts.append(("Semantic layer contract", "yaml", read("contract/v2_spec.yaml")))
    elif cond == "C1stale": parts.append(("Metric glossary", "markdown", read("glossary/v1.md")))
    elif cond != "C0": raise ValueError(cond)
    return "\n\n".join(f"## {t}\n\n```{lang}\n{body.strip()}\n```" for t, lang, body in parts)

def user_prompt(cond, question):
    return f"{context(cond)}\n\n## Question\n\n{question}\n"

def mcp_config(run_dir):
    return {"mcpServers": {"mp": {"command": f"{OPT}/venv/bin/python", "args": [
        f"{OPT}/mcp_server.py", "--db", f"{run_dir}/tpcds_pilot.duckdb", "--out", f"{run_dir}/answer.json",
        "--log", f"{run_dir}/sql_log.jsonl"]}}}

def claude_cmd(run_dir, max_turns=MAX_TURNS):
    return ["claude", "-p", "--model", MODEL, "--output-format", "stream-json", "--verbose",
            "--no-session-persistence", "--tools", "", "--strict-mcp-config", "--mcp-config", f"{run_dir}/mcp.json",
            "--allowedTools", ",".join(TOOLS), "--permission-mode", "dontAsk", "--setting-sources", "",
            "--disable-slash-commands", "--max-turns", str(max_turns), "--append-system-prompt", SYSTEM_PROMPT]

# variables of the *outer* session that would add context/plugins/skills or point at hidden paths
DROP_ENV = ["CLAUDE_ADDITIONAL_DIRECTORIES", "CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD", "CLAUDE_CODE_SYNC_PLUGINS",
            "CLAUDE_CODE_SYNC_SKILLS", "CLAUDE_CODE_REQUIRED_PLUGINS_HOLD", "CLAUDE_CODE_INCLUDE_PARTIAL_MESSAGES"]
CA_VARS = ["NODE_EXTRA_CA_CERTS", "SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE", "AWS_CA_BUNDLE", "GIT_SSL_CAINFO"]

def child_env(run_dir):
    env = dict(os.environ)
    for k in DROP_ENV: env.pop(k, None)
    for k in CA_VARS: env[k] = f"{OPT}/ca-bundle.crt"
    env["HOME"] = f"{run_dir}/home"
    env["PATH"] = f"/opt/node22/bin:{os.path.dirname(sys.executable)}:/usr/local/bin:/usr/bin:/bin"
    key = env.pop(OPENROUTER_KEY_ENV, None)      # never visible under its own name inside the sandbox
    if PROVIDER == "openrouter":
        env["ANTHROPIC_BASE_URL"] = RELAY.url         # local relay; it adds the real key, model and host pin
        env["ANTHROPIC_AUTH_TOKEN"] = "relay-local-not-a-secret"
        for k in ("NO_PROXY", "no_proxy"):
            env[k] = ",".join(filter(None, [env.get(k, ""), "127.0.0.1", "localhost"]))
        env["ANTHROPIC_API_KEY"] = ""                 # must be blank so the auth token is used
        for k in ("CLAUDE_CODE_PROVIDER_MANAGED_BY_HOST", "CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_CUSTOM_HEADERS"):
            env.pop(k, None)                          # outer cloud-session sign-in must not override the OpenRouter endpoint
        for k in ("ANTHROPIC_DEFAULT_SONNET_MODEL", "ANTHROPIC_DEFAULT_OPUS_MODEL", "ANTHROPIC_DEFAULT_HAIKU_MODEL", "ANTHROPIC_SMALL_FAST_MODEL"):
            env[k] = MODEL                            # any background call also goes to the model under test, never to a Claude model
        env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] = "1"
        env["ENABLE_TOOL_SEARCH"] = "false"         # else Claude Code adds a deferred placeholder tool that OpenRouter rejects (400)
                                                    # three times before retrying with the same two tools; this sends them first time
    return env

def openrouter_generations(ids, tries=10):   # ~110 s of backoff: some records appear after >40 s
    """Ask OpenRouter which host served each model call and what it cost. Missing data is logged as missing, never filled in."""
    key = os.environ.get(OPENROUTER_KEY_ENV); out = []
    for mid in ids:
        sm = RELAY.stream_meta.get(mid) if RELAY else None
        if sm and sm.get("provider_name") and sm.get("total_cost") is not None:
            out.append(dict(id=mid, ok=True, source="stream", **sm)); continue   # host + billed cost from OpenRouter's response itself
        # Claude Code sees Anthropic-format ids ("msg_<suffix>"); /generation needs the "gen-<ts>-<suffix>" id the relay saw
        gid = RELAY.gen_ids.get(mid[4:], mid) if (RELAY and mid.startswith("msg_")) else mid
        rec = dict(id=gid, ok=False, **({"message_id": mid} if gid != mid else {}))
        for i in range(tries):
            try:
                req = urllib.request.Request(f"{OPENROUTER_BASE}/v1/generation?" + urllib.parse.urlencode({"id": gid}),
                                             headers={"Authorization": f"Bearer {key}"})
                d = json.load(urllib.request.urlopen(req, timeout=30)).get("data") or {}
                if d.get("total_cost") is None or not d.get("provider_name"):
                    raise ValueError("generation record not ready (no provider_name/total_cost yet)")
                rec = dict(rec, ok=True, **{k: d.get(k) for k in ("provider_name", "model", "total_cost", "native_tokens_prompt",
                           "native_tokens_completion", "native_tokens_reasoning", "native_tokens_cached", "finish_reason", "cache_discount")})
                rec.pop("error", None)
                break
            except (urllib.error.URLError, ValueError, TimeoutError) as e:
                rec["error"] = str(e)[:200]; time.sleep(2 * (i + 1))   # the record can take a moment to appear
        out.append(rec)
    return out

def run_session(run_id, prompt, system_prompt=None, extra_files=None, keep_dir=False, max_turns=MAX_TURNS, cmd_mod=None, env_extra=None):
    """One isolated session. Returns (record_fields, raw_stdout)."""
    run_dir = f"{RUNS_DIR}/s{uuid.uuid4().hex[:12]}"   # opaque name: the cwd is visible to the model
    shutil.rmtree(run_dir, ignore_errors=True)
    os.makedirs(f"{run_dir}/home")
    os.link(f"{OPT}/tpcds_pilot.duckdb", f"{run_dir}/tpcds_pilot.duckdb")
    json.dump(mcp_config(run_dir), open(f"{run_dir}/mcp.json", "w"))
    for name, text in (extra_files or {}).items():
        open(f"{run_dir}/{name}", "w").write(text)
    cmd = ["/opt/mp/sandbox.sh", run_dir] + claude_cmd(run_dir, max_turns)
    if system_prompt is not None:
        cmd[cmd.index("--append-system-prompt") + 1] = system_prompt
    if cmd_mod: cmd = cmd_mod(cmd)
    env = child_env(run_dir); env.update(env_extra or {})
    n_err0 = len(RELAY.errors) if RELAY else 0
    t0 = time.time(); started = dt.datetime.now(dt.timezone.utc).isoformat()
    try:
        p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=RUN_TIMEOUT_S, env=env)
        out, err, rc, timed_out = p.stdout, p.stderr, p.returncode, False
    except subprocess.TimeoutExpired as e:
        out, err, rc, timed_out = (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or ""), "timeout", -9, True
    wall = time.time() - t0
    events = []
    for line in out.splitlines():
        try: events.append(json.loads(line))
        except json.JSONDecodeError: pass
    init = next((e for e in events if e.get("type") == "system" and e.get("subtype") == "init"), None)
    res = next((e for e in reversed(events) if e.get("type") == "result"), None)
    answer = None
    if os.path.exists(f"{run_dir}/answer.json"):
        answer = json.load(open(f"{run_dir}/answer.json"))
    sql_log = open(f"{run_dir}/sql_log.jsonl").read() if os.path.exists(f"{run_dir}/sql_log.jsonl") else ""
    tools_seen = sorted(init.get("tools", [])) if init else None
    mcp_status = {s.get("name"): s.get("status") for s in (init or {}).get("mcp_servers", [])}
    init_ok = bool(init) and tools_seen == sorted(TOOLS) and mcp_status.get("mp") == "connected"
    rl = [e["rate_limit_info"] for e in events if e.get("type") == "rate_limit_event" and e.get("rate_limit_info")]
    rate = {w: v.get("utilization") for w, v in (rl[-1].get("unifiedWindows") or {}).items()} if rl else None
    usage = (res or {}).get("usage", {})
    gen_ids = list(dict.fromkeys(e["message"]["id"] for e in events if e.get("type") == "assistant" and (e.get("message") or {}).get("id")))
    if PROVIDER == "openrouter" and OR_LOOKUP == "later":
        gens = [dict(id=g, ok=False, deferred=True) for g in gen_ids]   # looked up by the background thread, see DeferredLookup
    else:
        gens = openrouter_generations(gen_ids) if PROVIDER == "openrouter" else None
    served_by = sorted({g["provider_name"] for g in gens if g.get("provider_name")}) if gens else None
    provider_cost = round(sum(g["total_cost"] or 0 for g in gens), 6) if gens and all(g["ok"] for g in gens) else None
    rec = dict(started_at=started, wall_s=round(wall, 2), exit_code=rc, timed_out=timed_out,
               init_ok=init_ok, tools=tools_seen, mcp_status=mcp_status,
               result_subtype=(res or {}).get("subtype"), terminal_reason=(res or {}).get("terminal_reason"),
               is_error=(res or {}).get("is_error"), result_text=((res or {}).get("result") or "")[:500],
               num_turns=(res or {}).get("num_turns"), cost_usd=(res or {}).get("total_cost_usd"),
               duration_ms=(res or {}).get("duration_ms"), duration_api_ms=(res or {}).get("duration_api_ms"),
               usage={k: usage.get(k) for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")},
               provider=PROVIDER, provider_only=OR_ONLY or None, served_by=served_by, provider_cost_usd=provider_cost, generations=gens,
               rate_limit_utilization=rate, session_id=(res or {}).get("session_id"), answer=answer, sql_calls=sql_log.count('"query"'),
               stderr_tail=err[-400:] if err else "",
               upstream_errors=(RELAY.errors[n_err0:][:5] if RELAY else None))   # OpenRouter error text (with >1 worker it may include a parallel session's)
    if not keep_dir:
        shutil.rmtree(run_dir, ignore_errors=True)
    return rec, out, sql_log

RATE_WORDS = ("usage limit", "rate limit", "rate_limit", "limit reached", "overloaded", "429",
              "insufficient credits", "402", "payment required",
              "hour limit", "hit your")   # Claude plan: "you've hit your 5-hour limit" (added 2026-12-14)   # out of OpenRouter credit: stop, don't count as a failure

def classify(rec):
    """-> (status, harness_failure_reason|None). Turn-cap and no-answer are model outcomes, not harness failures."""
    if rec["timed_out"]: return "harness_failure", "timeout"
    txt = (rec["result_text"] or "").lower()
    if rec["terminal_reason"] == "api_error" or (rec["is_error"] and rec["result_subtype"] not in ("error_max_turns",)):
        if any(w in txt for w in RATE_WORDS): return "rate_limited", "rate_limit"
        return "harness_failure", "api_error: " + txt[:120]
    if not rec["init_ok"]: return "harness_failure", f"init_check_failed tools={rec['tools']} mcp={rec['mcp_status']}"
    if rec["result_subtype"] is None: return "harness_failure", f"no_result_event exit={rec['exit_code']}"
    if rec["result_subtype"] == "error_max_turns": return "turn_cap_hit", None
    if rec["answer"] is None: return "no_submission", None
    return "ok", None

def now(): return dt.datetime.now(dt.timezone.utc).isoformat()

class Stop(Exception): pass

def execute(spec, qtext, log_path, lock, sleeper=None, last_attempt=0, counted=0):
    """last_attempt: highest attempt number already logged for this run (new attempts are numbered after it, so no
    transcript is overwritten); counted: logged attempts that count toward MAX_ATTEMPTS (limit refusals do not)."""
    run_id = spec["run_id"]
    prompt = user_prompt(spec["condition"], qtext)
    for attempt in range(last_attempt + 1, last_attempt + 1 + MAX_ATTEMPTS - counted):
        rec, out, sql_log = run_session(f"{run_id}__a{attempt}", prompt)
        status, why = classify(rec)
        full = dict(run_id=run_id, attempt=attempt, question_id=spec["qid"], condition=spec["condition"], arm=spec["arm"],
                    rep=spec["rep"], model=MODEL, questions_file=QFILE, questions_sha256=QFILE_SHA, status=status, harness_failure=(status == "harness_failure"),
                    harness_failure_reason=why, max_turns=MAX_TURNS, flags=claude_cmd("<run>")[:-1] + ["<system prompt>"],
                    system_prompt_sha256=sha(SYSTEM_PROMPT), context_sha256=sha(context(spec["condition"])),
                    prompt_sha256=sha(prompt), run_db_sha256=RUN_DB_SHA, logged_at=now(), **rec)
        os.makedirs(f"{OUT}/transcripts", exist_ok=True); os.makedirs(f"{OUT}/sql_logs", exist_ok=True)
        gzip.open(f"{OUT}/transcripts/{run_id}__a{attempt}.jsonl.gz", "wt").write(out)
        if sql_log: open(f"{OUT}/sql_logs/{run_id}__a{attempt}.jsonl", "w").write(sql_log)
        with lock, open(log_path, "a") as f:
            f.write(json.dumps(full) + "\n")
        print(f"{run_id} a{attempt} {status} turns={rec['num_turns']} cost={run_cost(full)} served_by={rec['served_by']} wall={rec['wall_s']}s {why or ''}", flush=True)
        if LOOKUP:
            LOOKUP.put(run_id, attempt, [g["id"] for g in (rec.get("generations") or [])])
        if COST_CAP is not None:
            with lock: SPENT[0] += run_cost(full) or 0
            if SPENT[0] >= COST_CAP: raise Stop(f"cost cap ${COST_CAP} reached (${SPENT[0]:.2f} logged)")
        if status == "rate_limited": raise Stop(run_id)
        if status != "harness_failure": return
    return

COST_CAP = None; SPENT = [0.0]
OR_LOOKUP = "now"          # "later": look up OpenRouter generations in a background thread, not inside the session's worker
LOOKUP = None; STOP_EVT = threading.Event()

class DeferredLookup:
    """--or-lookup later. OpenRouter's /generation record often appears only after the harness's ~20 s retry window, which
    made each session wait ~21 s (median) after the model had finished. Here a background thread waits DELAY_S after each
    session, looks its generations up and appends one line per run to <log dir>/generations_deferred.jsonl
    (run_id, attempt, generations, served_by, provider_cost_usd). runs.jsonl keeps the ids, marked deferred.
    The cost still counts toward --max-cost, and the grid waits for the queue to drain before it exits."""
    DELAY_S = 60
    def __init__(self, path, lock):
        import queue
        self.path, self.lock, self.q = path, lock, queue.Queue()
        threading.Thread(target=self._loop, daemon=True).start()
    def put(self, run_id, attempt, ids):
        self.q.put((time.time() + self.DELAY_S, run_id, attempt, ids))
    def _loop(self):
        while True:
            due, run_id, attempt, ids = self.q.get()
            try:
                time.sleep(max(0, due - time.time()))
                gens = openrouter_generations(ids)
                ok = bool(gens) and all(g["ok"] for g in gens)
                cost = round(sum(g["total_cost"] or 0 for g in gens), 6) if ok else None
                line = dict(run_id=run_id, attempt=attempt, looked_up_at=now(), generations=gens,
                            served_by=sorted({g["provider_name"] for g in gens if g.get("provider_name")}), provider_cost_usd=cost)
                with self.lock:
                    with open(self.path, "a") as f: f.write(json.dumps(line) + "\n")
                    SPENT[0] += cost or 0
                    if COST_CAP is not None and SPENT[0] >= COST_CAP and not STOP_EVT.is_set():
                        STOP_EVT.set(); print(f"STOPPED at cost cap ${COST_CAP} reached (${SPENT[0]:.2f} looked up) - rerun the same command to resume", flush=True)
            finally:
                self.q.task_done()
    def drain(self): self.q.join()

def run_cost(r):
    """Cost of one logged attempt: what OpenRouter billed, or Claude Code's list-price figure for Anthropic runs."""
    return r.get("provider_cost_usd") if r.get("provider", "anthropic") == "openrouter" else r.get("cost_usd")

def is_limit_refusal(r):
    """A rate/usage/credit-limit refusal: never counts toward MAX_ATTEMPTS. Also catches attempts logged as
    harness_failure before "hour limit" was added to RATE_WORDS (the log itself is append-only and never edited)."""
    return r["status"] == "rate_limited" or (r["status"] == "harness_failure" and
                                             any(w in (r.get("harness_failure_reason") or "") for w in RATE_WORDS))

def log_state(log_path):
    """-> (done run_ids, {run_id: highest attempt logged}, {run_id: attempts counted toward MAX_ATTEMPTS})"""
    done, last, counted = set(), {}, {}
    if os.path.exists(log_path):
        for l in open(log_path):
            r = json.loads(l); rid = r["run_id"]
            last[rid] = max(last.get(rid, 0), r["attempt"])
            if is_limit_refusal(r): continue
            counted[rid] = counted.get(rid, 0) + 1
            if r["status"] != "harness_failure" or counted[rid] >= MAX_ATTEMPTS:
                done.add(rid)
    return done, last, counted

def done_ids(log_path):
    return log_state(log_path)[0]

def grid(kind, qs, conds, ids, reps=1, drift_conds=("C2v2",)):
    specs = []
    for q in qs:
        if ids and q["id"] not in ids: continue
        if kind in ("main", "all"):
            for c in conds:
                for r in range(1, reps + 1):
                    specs.append(dict(run_id=f"{q['id']}__{c}__r{r}", qid=q["id"], condition=c, arm="main", rep=r))
        if kind in ("drift", "all") and q["drift"]:
            for dc in drift_conds:
                for r in range(1, reps + 1):
                    specs.append(dict(run_id=f"{q['id']}__{dc}__r{r}", qid=q["id"], condition=dc, arm="drift", rep=r))
    return specs

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--grid", default="main", choices=["main", "drift", "all"])
    ap.add_argument("--ids", default=""); ap.add_argument("--conds", default="C0,C1,C2")
    ap.add_argument("--drift-conds", default="C2v2")   # e.g. C2v2,C2specv2
    ap.add_argument("--reps", type=int, default=1); ap.add_argument("--workers", type=int, default=2); ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--log", default=None, help="default: runs/<tag>/runs.jsonl, or runs/runs.jsonl without --tag")
    ap.add_argument("--model", default=MODEL); ap.add_argument("--provider", default="anthropic", choices=["anthropic", "openrouter"])
    ap.add_argument("--tag", default=None); ap.add_argument("--questions", default="questions/pilot.jsonl")
    ap.add_argument("--max-cost", type=float, default=None)
    ap.add_argument("--or-only", default="", help="OpenRouter host(s) allowed to serve, comma-separated (openrouter only)")
    ap.add_argument("--or-lookup", default="now", choices=["now", "later"],
                    help="when to ask OpenRouter for host and cost: inside each session (now) or in a background thread (later)")
    a = ap.parse_args()
    global RUN_DB_SHA, COST_CAP, QFILE, QFILE_SHA, OR_LOOKUP, LOOKUP
    out_dir = configure(a.model, a.provider, a.tag, a.or_only.split(","))
    a.log = a.log or f"{out_dir}/runs.jsonl"
    os.makedirs(os.path.dirname(a.log), exist_ok=True)
    RUN_DB_SHA = file_sha(f"{OPT}/tpcds_pilot.duckdb")
    COST_CAP = a.max_cost
    if os.path.exists(a.log):
        SPENT[0] = sum(run_cost(json.loads(l)) or 0 for l in open(a.log))
    deferred_path = os.path.join(os.path.dirname(a.log), "generations_deferred.jsonl")
    if os.path.exists(deferred_path):   # costs found by an earlier --or-lookup later run
        SPENT[0] += sum(json.loads(l).get("provider_cost_usd") or 0 for l in open(deferred_path))
    print(f"model={MODEL} provider={PROVIDER} only={OR_ONLY or '-'} log={a.log} spent_so_far=${SPENT[0]:.2f} cap={COST_CAP}", flush=True)
    if COST_CAP is not None and SPENT[0] >= COST_CAP: sys.exit("cost cap already reached; raise --max-cost to continue")
    QFILE = a.questions; QFILE_SHA = file_sha(os.path.join(ROOT, QFILE))
    qs = [json.loads(l) for l in open(os.path.join(ROOT, a.questions))]
    qtext = {q["id"]: q["text"] for q in qs}
    specs = grid(a.grid, qs, a.conds.split(","), set(filter(None, a.ids.split(","))), a.reps, tuple(a.drift_conds.split(",")))
    done, last_att, counted = log_state(a.log)
    todo = [s for s in specs if s["run_id"] not in done]
    if a.limit: todo = todo[: a.limit]
    print(f"{len(specs)} runs in grid, {len(specs) - len(todo)} already done, running {len(todo)}", flush=True)
    lock = threading.Lock(); stop = STOP_EVT
    if PROVIDER == "openrouter" and a.or_lookup == "later":
        OR_LOOKUP = "later"; LOOKUP = DeferredLookup(deferred_path, lock)
    def work(s):
        if stop.is_set(): return
        try: execute(s, qtext[s["qid"]], a.log, lock, last_attempt=last_att.get(s["run_id"], 0), counted=counted.get(s["run_id"], 0))
        except Stop as e:
            stop.set(); print("STOPPED at", e, "- rate limit, credit or cost cap; rerun the same command to resume", flush=True)
    with ThreadPoolExecutor(a.workers) as ex: list(ex.map(work, todo))
    if LOOKUP:
        print("waiting for deferred OpenRouter lookups ...", flush=True); LOOKUP.drain(); print("deferred lookups done", flush=True)

if __name__ == "__main__":
    main()
