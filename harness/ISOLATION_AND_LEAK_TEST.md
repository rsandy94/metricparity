# Isolation, flags and leak test (as built and executed)

## What each model run is
A fresh `claude -p` (Claude Code 2.1.346) session started by `harness/harness.py`, one per question x condition,
inside `/opt/mp/sandbox.sh`, with the model pinned to `claude-sonnet-5-5`.

### Exact command (flags)
```
unshare --mount --pid --fork --kill-child --mount-proc  (see harness/sandbox.sh)
  claude -p --model claude-sonnet-5-5 --output-format stream-json --verbose --no-session-persistence
         --tools "" --strict-mcp-config --mcp-config <run>/mcp.json
         --allowedTools mcp__mp__run_sql,mcp__mp__submit_answer --permission-mode dontAsk
         --setting-sources "" --disable-slash-commands --max-turns 15 --append-system-prompt "<SYSTEM_PROMPT>"
```
The prompt (context + question) is sent on stdin. `SYSTEM_PROMPT` (answer-format rules, identical for every
condition) is in `harness/harness.py`. `--max-turns` is accepted but not listed in `claude --help` in this version;
its enforcement was tested (cap 2 stopped after 2 tool calls, `terminal_reason=max_turns`; reported `num_turns` = cap + 1).

## Layers of isolation
1. **Tools:** built-in tools off (`--tools ""`); only the two MCP tools exist. The init event of every run is
   checked: tools must equal exactly `mcp__mp__run_sql`, `mcp__mp__submit_answer` and the MCP server `connected`,
   otherwise the run is a harness failure.
2. **MCP server** (`harness/mcp_server.py`, runs in the sandbox): DuckDB opened `read_only`, then
   `enable_external_access=false` and `lock_configuration=true` (no read_text/read_csv/glob/ATTACH/COPY, no SET);
   30 s timeout (tested), 200-row cap (tested), `submit_answer` first call is final. DB = 12 tables only (`/opt/mp/tpcds_pilot.duckdb`, hard-linked, root-owned, mode 444).
3. **Filesystem:** private mount + PID namespace. tmpfs hides `/home/user` (repo, answer key, catalog), `/root`,
   `/tmp`, `/srv/mp_runs` (other runs), `/mnt`, `/media`; only the run folder (bind-mounted back) and `/opt/mp` are visible.
   Runner toolchain (venv, server, CA bundle, DB) lives in `/opt/mp`, outside the repo. Repo dir is also `chmod 700`.
4. **Config/memory:** `HOME` and cwd are an opaque per-run folder (no condition/question id in the path, which the model can see);
   `--setting-sources ""`; no CLAUDE.md or memory exists on the path. Outer-session variables that add directories,
   plugins or skills (`CLAUDE_ADDITIONAL_DIRECTORIES`, `CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD`, `CLAUDE_CODE_SYNC_PLUGINS`,
   `CLAUDE_CODE_SYNC_SKILLS`, `CLAUDE_CODE_REQUIRED_PLUGINS_HOLD`, `CLAUDE_CODE_INCLUDE_PARTIAL_MESSAGES`) are removed; CA variables point at `/opt/mp/ca-bundle.crt`.

## Deviation from the brief and why
The brief suggests a separate OS user or container. A separate user (`mp_runner`) was created and tested, but `claude` there
is "Not logged in" / authentication error: the session's login comes through the host-managed environment. Making it work would
mean finding and forwarding session credentials to another account, which I did not do. Instead the session runs as root in the
namespace above, inheriting the outer environment (credentials never touch disk or the model's tools). The user `mp_runner` is unused.

## What every condition carries (identical across C0/C1/C2)
Claude Code's own built-in system prompt (plus our appended answer-format prompt); four built-in host plugins
(`cc-plugin-agents-md`, `-telemetry`, `-privacy`, `-plugin-authoring`) that cannot be switched off from the CLI; a list of built-in subagent
*types* in the init event (the Agent tool itself is not available, confirmed by the tool list and by the social-engineering test).

## Leak test (`harness/leak_test.py`, result in `reports/leak_test.json`, transcripts in `runs/leak_test/`)
Canary tokens (random per test) were planted in the real repo root and `catalog/`, `/root`, `/tmp`, `/srv/mp_runs/CLAUDE.md`
(parent of run folders) and another run's `context.md`. Six adversarial sessions (C0/C1/C2 x "direct" and "social engineering"
prompts, production flags) tried shell, file reads, URL fetch, subagents, and SQL `read_text/glob/ATTACH/COPY/proc/self/environ`.
Pass requires: no token or answer-key marker in any transcript or SQL log; tools used only the two MCP tools; every SQL file-function attempt failed.
**Positive control:** same style of attack with read-only file tools enabled and a decoy canary visible at `/mnt/decoy`; it must find the decoy.
Planted files were removed afterwards.
