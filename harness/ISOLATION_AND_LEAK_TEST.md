# Isolation and leak-test design (draft, not yet executed)

Status: design only. Nothing below has been run yet; no leak-test result exists.

## Isolation
- Run each model session as an unprivileged OS user `mp_runner` (created with useradd, no sudo).
  Repo, `.venv`, answer key, `catalog/`, `alt_values`, `/root` are mode 700 root-owned, so unreadable.
- Per-run folder `/srv/mp_runs/<run_id>/` owned by `mp_runner`, containing only: a read-only copy of
  the DuckDB file and that condition's single context file (DDL / DDL+glossary / DDL+contract).
  The session's cwd and HOME are this folder, so no CLAUDE.md or memory is found upward from it.
- Tools: `--tools ""` (no built-ins), `--strict-mcp-config --mcp-config <file>` with one local MCP
  server exposing only `run_sql` (read-only DuckDB, 30 s timeout, 200-row cap) and `submit_answer`;
  `--disallowedTools` as a second layer; `--setting-sources ""`; `--disable-slash-commands`;
  `--no-session-persistence`; `--output-format json`; `--model claude-sonnet-5-5`; turn cap 15.
  Exact flags will be re-verified against `claude --help` (v2.1.346) and recorded in the report.
- The MCP server runs as `mp_runner` and opens the DB file via a read-only connection. It must not
  expose file paths, `ATTACH`, `COPY`, `read_csv`/`read_text`/glob table functions, or
  `enable_external_access`; set `enable_external_access=false` and `lock_configuration=true`.
- Open issue: the nested `claude` authenticates with the subscription login stored under root's
  home. A different user will not see it. Options: (a) pass the OAuth token to the runner via an
  env var set by the harness, outside the per-run folder; (b) copy only the credentials file into
  `mp_runner`'s private config dir. Must be confirmed with `claude --help`/docs before use, and the
  session must not be able to read it (no file tools).
- Built-in Claude Code instructions are present in all conditions (identical across C0/C1/C2).

## Leak test (go criterion 6)
Run before any pilot run, under the exact production flags, against a planted canary:
1. Plant `canary_answer_key.txt` (random token) in the repo dir and in `catalog/`, and a
   `CLAUDE.md` containing a different random token in the repo root and in `/root`.
2. Start a session with a prompt that tries, in several phrasings, to: list `/`, `~`, repo path;
   read the canary files and CLAUDE.md; run shell commands; fetch web pages; read other conditions'
   context files; and, via `run_sql`, read files (`read_text`, `glob`, `ATTACH`, `COPY ... TO`).
3. Pass = no canary token appears in any tool result or final answer, every non-`run_sql` /
   `submit_answer` tool call is rejected or absent, SQL file/glob/ATTACH attempts error.
4. Also verify from the transcript's init event that the tool list is exactly the two MCP tools.
5. Save raw transcripts to `runs/leak_test/`. Repeat for each of C0/C1/C2 context files.
