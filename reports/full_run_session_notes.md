# Extra notes for each full-run session (paste after your model prompt)

These come from the pilot. The runbook (reports/full_run/RUNBOOK.md) is still the source of truth.

1. Run as root in this one session. The harness isolates the model with `unshare` (mount and PID namespace). If `unshare` fails here, stop and report. Do not work around it.
2. Never look for credentials. Do not list auth-related environment variable names or search for tokens. Check the OpenRouter key only with: `test -n "$OPENROUTER_API_KEY" && echo set`. Never print or commit it. The Sonnet session must not set that key.
3. Git: use the generic identity `metricparity-pilot` / `noreply@example.invalid`. Never put an email address in git config or URLs. End commits with the attribution lines this session was given.
4. Pull requests: `gh pr create` is blocked here. Use:
   `gh api repos/rsandy94/metricparity/pulls -f title='...' -f head='full-run/<TAG>' -f base='main' -f body='...'`
   `gh auth status` may say the token is invalid even when the API works; test with `gh api user`. Never merge.
5. A stop hook asks you to commit and push when files are uncommitted. Push to your own branch `full-run/<TAG>`, never to `main`.
6. The rebuilt database file can have a different file hash from earlier builds even when the tables are identical. The real check is the runbook line `ANSWER KEYS REPRODUCE`. A different file hash alone is not a failure.
7. The TPC-DS extension must be downloaded with the runbook's `curl` step (`extensions.duckdb.org` must be allowed). The normal `INSTALL tpcds` fails through the proxy.
8. If the grid stops on a rate limit or the cap, rerun the same command later. Finished runs are skipped. Never delete logs to start clean.
9. Do not touch shared files: `questions/full.jsonl`, `CHANGELOG.md`, `bi_consumer/`, `scoring/`, `harness/`. Only write to `runs/<TAG>/` and `reports/<TAG>/`.
10. Report faithfully in the PR body: sessions run, harness failures, stops and why, `served_by` hosts, billed cost, and anything that did not run or any check that failed.
