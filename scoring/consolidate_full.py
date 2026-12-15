"""Consolidate the full run across models: one set of tables for the final report.

Reads, per model tag: runs/<tag>/runs.jsonl, runs/<tag>/scored.jsonl (written by scoring/summarize.py, unchanged),
the provider cost backfill files, reports/<tag>/leak_test.json; plus questions/full.jsonl and catalog/metrics.yaml.
Writes reports/final/consolidated.json and prints it. Counts and exact statistics only: no LLM judge, no estimates,
no random numbers (so every figure reproduces byte for byte).

  python -I scoring/consolidate_full.py
"""
import json, os, sys, math, collections
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, R)
from scoring.summarize import final_records

TAGS = ["sonnet_5_5", "deepseek_v4_1_flash", "qwen_3_8_flash"]
LABEL = {"sonnet_5_5": "Sonnet 5.5", "deepseek_v4_1_flash": "DeepSeek V4.1 Flash", "qwen_3_8_flash": "Qwen 3.8 Flash"}
CONDS = ["C0", "C1", "C2spec", "C2"]
DRIFT_ARMS = ["drift_stale", "drift_C2v2", "drift_C2specv2"]
AXES = [f"A{i}" for i in range(1, 13)]
C = "correct_0.001"


def jl(p): return [json.loads(l) for l in open(p)] if os.path.exists(p) else []
def pct(k, n): return round(100 * k / n, 1) if n else None


def wilson(k, n, z=1.959964):
    """95% Wilson score interval, in percent. Treats runs as independent (they are clustered by question: see the
    question-level figures and the paired tests, which respect that)."""
    if not n: return None
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(100 * (c - h), 1), round(100 * (c + h), 1)]


def sign_test(pos, neg):
    """Exact two-sided sign test (ties dropped)."""
    n = pos + neg
    if n == 0: return 1.0
    k = min(pos, neg)
    p = 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return float(f"{min(1.0, p):.3g}")


def rate(rows, key):
    k = sum(1 for s in rows if s.get(key)); return dict(k=k, n=len(rows), pct=pct(k, len(rows)), ci95=wilson(k, len(rows)))


def outcome(s):
    """One label per scored answer: correct / refused / alt:<id> (first matched alternative) / other / no_answer."""
    if not s["answerable"]: return "refused" if s.get("refused") else "answered_oos"
    if s.get(C): return "correct"
    if s.get("refused"): return "refused"
    if not s.get("answered"): return "no_answer"
    a = s.get("attribution") or ["other"]
    return "other" if a == ["other"] else "alt:" + "|".join(sorted(a))


def main():
    qs = {q["id"]: q for q in jl(f"{R}/questions/full.jsonl")}
    import yaml
    cat = yaml.safe_load(open(f"{R}/catalog/metrics.yaml"))["metrics"]
    alt_axes = {(m["id"], a["id"]): a["axes"] for m in cat for a in m["alternatives"]}
    answerable = sorted(q for q in qs if qs[q]["answerable"]); oos = sorted(q for q in qs if not qs[q]["answerable"])
    pilot_ids = {f"q{i:02d}" for i in range(1, 51)}
    out = dict(models={t: LABEL[t] for t in TAGS}, questions=dict(total=len(qs), answerable=len(answerable), out_of_scope=len(oos),
               drift=sorted(q for q in qs if qs[q]["drift"])))

    S, F, A = {}, {}, {}
    for t in TAGS:
        A[t] = jl(f"{R}/runs/{t}/runs.jsonl"); F[t] = final_records(A[t]); S[t] = jl(f"{R}/runs/{t}/scored.jsonl")

    # ---------- 1. completeness and protocol identity ----------
    expected = {(q, c, "main", r) for q in qs for c in CONDS for r in (1, 2, 3)} | \
               {(q, c, "drift", r) for q in out["questions"]["drift"] for c in ("C2v2", "C2specv2") for r in (1, 2, 3)}
    comp = {}
    for t in TAGS:
        got = collections.Counter((r["question_id"], r["condition"], r["arm"], r["rep"]) for r in F[t])
        att = A[t]
        comp[t] = dict(
            expected_runs=len(expected), final_runs=len(F[t]), missing=len(expected - set(got)), extra=len(set(got) - expected),
            duplicates=sum(1 for v in got.values() if v > 1), attempts=len(att),
            final_status=dict(collections.Counter(r["status"] for r in F[t])),
            attempt_status=dict(collections.Counter(r["status"] for r in att)),
            harness_failure_attempts=sum(1 for r in att if r["harness_failure"]),
            harness_failure_attempts_not_usage_limit=sum(1 for r in att if r["harness_failure"] and not any(
                w in (r.get("harness_failure_reason") or "") for w in ("hour limit", "hit your", "usage limit", "rate limit"))),
            final_runs_harness_failure=sum(1 for r in F[t] if r["harness_failure"]),
            model=sorted({r["model"] for r in F[t]}), provider=sorted({r["provider"] for r in F[t]}),
            host_pinned=sorted({",".join(r.get("provider_only") or []) for r in F[t]}),
            questions_sha256=sorted({r["questions_sha256"] for r in F[t]}),
            system_prompt_sha256=sorted({r["system_prompt_sha256"] for r in F[t]}),
            run_db_sha256=sorted({r["run_db_sha256"] for r in F[t]}),
            max_turns=sorted({r["max_turns"] for r in F[t]}),
            flags_variants=len({json.dumps([x for x in r["flags"] if x != r["model"]]) for r in F[t]}),
            tools_exposed=sorted({json.dumps(r.get("tools")) for r in F[t]}),
            scored_rows=len(S[t]))
    ctx = {c: {t: sorted({r["context_sha256"] for r in F[t] if r["condition"] == c}) for t in TAGS}
           for c in CONDS + ["C2v2", "C2specv2"]}
    flags_same = len({json.dumps([x for x in r["flags"] if x != r["model"]]) for t in TAGS for r in F[t]}) == 1
    out["completeness"] = comp
    out["identity_across_models"] = dict(
        questions_sha256_same=len({h for t in TAGS for h in comp[t]["questions_sha256"]}) == 1,
        system_prompt_sha256_same=len({h for t in TAGS for h in comp[t]["system_prompt_sha256"]}) == 1,
        context_sha256_same_per_condition={c: len({h for t in TAGS for h in v[t]}) == 1 for c, v in ctx.items()},
        cli_flags_same_except_model=flags_same,
        max_turns_same=len({m for t in TAGS for m in comp[t]["max_turns"]}) == 1,
        run_db_sha256_same=len({h for t in TAGS for h in comp[t]["run_db_sha256"]}) == 1,
        run_db_note="each session rebuilt the DuckDB file; the byte hash differs per build (it also differed between pilot "
                    "rebuilds). Content identity rests on each session's 'ANSWER KEYS REPRODUCE' check (see the run PRs).")

    # ---------- 2. per model x condition ----------
    main_rows = lambda t, c: [s for s in S[t] if s["arm"] == "main" and s["condition"] == c]
    per = {}
    for t in TAGS:
        per[t] = {}
        for c in CONDS:
            rows = main_rows(t, c); ans = [s for s in rows if s["answerable"]]; o = [s for s in rows if not s["answerable"]]
            per[t][c] = dict(
                answerable_runs=len(ans), correct_0_1pct=rate(ans, C), correct_1pct=rate(ans, "correct_0.01"),
                correct_5pct=rate(ans, "correct_0.05"), agrees_bi_own=rate(ans, "agrees_bi_own"),
                agrees_bi_contract=rate(ans, "agrees_bi_contract"), agrees_bi_stress=rate(ans, "agrees_bi_stress"),
                oos_runs=len(o), correct_refusals_oos=sum(1 for s in o if s.get("correct_refusal")),
                false_refusals_answerable=sum(1 for s in ans if s.get("false_refusal")),
                turn_cap_hits=sum(1 for s in rows if s["turn_cap_hit"]), no_submission=sum(1 for s in rows if s["no_submission"]),
                wrong=sum(1 for s in ans if s.get("wrong")),
                # question level: a question counts as correct when at least 2 of its 3 reps are correct
                questions_majority_correct=sum(1 for q in answerable if sum(1 for s in ans if s["question_id"] == q and s.get(C)) >= 2),
                questions_all_reps_correct=sum(1 for q in answerable if sum(1 for s in ans if s["question_id"] == q and s.get(C)) == 3))
    out["per_model_condition"] = per
    pooled = {}
    for c in CONDS:
        ans = [s for t in TAGS for s in main_rows(t, c) if s["answerable"]]
        pooled[c] = dict(answerable_runs=len(ans), correct_0_1pct=rate(ans, C), agrees_bi_own=rate(ans, "agrees_bi_own"),
                         agrees_bi_contract=rate(ans, "agrees_bi_contract"), agrees_bi_stress=rate(ans, "agrees_bi_stress"))
    out["pooled_all_models"] = pooled

    # ceiling: how often the independent dashboard (BI-own) itself equals the canonical answer
    bi = json.load(open(f"{R}/bi_consumer/bi_answers_full.json"))
    from scoring.score import match_q
    bi_own_canon = [q for q in answerable if match_q(bi["bi_own"][q], qs[q]["expected"], 0.001)]
    bi_stress_canon = [q for q in answerable if match_q(bi["bi_stress"][q], qs[q]["expected"], 0.001)]
    out["dashboards_vs_canonical"] = dict(
        bi_own_equals_canonical_questions=len(bi_own_canon), bi_stress_equals_canonical_questions=len(bi_stress_canon),
        bi_contract_v1_equals_canonical_questions=sum(1 for q in answerable if match_q(bi["bi_contract_v1"][q], qs[q]["expected"], 0.001)),
        answerable_questions=len(answerable),
        note="an agent that is always canonical agrees with BI-own on at most this many questions")

    # ---------- 3. paired condition contrasts (question level, exact sign test) ----------
    def qcorrect(t, c, key=C):
        d = collections.Counter()
        for s in main_rows(t, c):
            if s["answerable"] and s.get(key): d[s["question_id"]] += 1
        return d
    contrasts = {}
    for t in TAGS + ["pooled"]:
        contrasts[t] = {}
        for a, b in [("C0", "C1"), ("C0", "C2spec"), ("C0", "C2"), ("C1", "C2"), ("C2spec", "C2"), ("C1", "C2spec")]:
            if t == "pooled":
                ca = collections.Counter(); cb = collections.Counter()
                for m in TAGS: ca.update({(m, q): v for q, v in qcorrect(m, a).items()}); cb.update({(m, q): v for q, v in qcorrect(m, b).items()})
                keys = [(m, q) for m in TAGS for q in answerable]
            else:
                ca, cb, keys = qcorrect(t, a), qcorrect(t, b), answerable
            better = sum(1 for k in keys if cb[k] > ca[k]); worse = sum(1 for k in keys if cb[k] < ca[k])
            contrasts[t][f"{a}->{b}"] = dict(units=len(keys), better=better, worse=worse, tied=len(keys) - better - worse,
                                             sign_test_p=sign_test(better, worse))
    out["paired_contrasts_question_level"] = dict(
        unit="question (per model) or model x question (pooled); compares the number of correct reps out of 3", results=contrasts)

    # ---------- 4. breakdowns of C0 (no definitions) ----------
    def brk(keyf):
        res = {}
        for t in TAGS:
            for c in ("C0", "C2"):
                for s in main_rows(t, c):
                    if not s["answerable"]: continue
                    k = keyf(s)
                    d = res.setdefault(k, {}).setdefault(f"{t}:{c}", [0, 0])
                    d[1] += 1; d[0] += bool(s.get(C))
        return {k: {kk: dict(k=v[0], n=v[1], pct=pct(*v)) for kk, v in sorted(d.items())} for k, d in sorted(res.items())}
    out["breakdown_by_template"] = brk(lambda s: s["template"])
    out["breakdown_by_metric"] = brk(lambda s: qs[s["question_id"]]["metric_id"])
    out["breakdown_by_question_set"] = brk(lambda s: "pilot_q01_q50" if s["question_id"] in pilot_ids else "new_q51_q100")

    # ---------- 5. attribution of wrong answers ----------
    att_out = {}
    for t in TAGS + ["pooled"]:
        rows = [s for m in (TAGS if t == "pooled" else [t]) for s in S[m] if s["arm"] == "main" and s.get("wrong")]
        axis, alt, src = collections.Counter(), collections.Counter(), collections.Counter()
        by_cond = collections.Counter(s["condition"] for s in rows)
        other_by_cond = collections.Counter(s["condition"] for s in rows if s["attribution"] == ["other"])
        other_by_metric = collections.Counter(qs[s["question_id"]]["metric_id"] for s in rows if s["attribution"] == ["other"])
        for s in rows:
            q = qs[s["question_id"]]; mid = q["metric_id"].split(":")[1]
            if s["attribution"] == ["other"]: src["other"] += 1; continue
            src["pre_registered" if s.get("attribution_preregistered", ["other"]) != ["other"] else "observed_in_pilot_only"] += 1
            seen = set()
            for a in s["attribution"]:
                alt[f"{mid}.{a}"] += 1; seen.update(alt_axes[(mid, a)])
            for ax in seen: axis[ax] += 1
        att_out[t] = dict(wrong_answers=len(rows), by_condition=dict(by_cond), by_source=dict(src),
                          other_by_condition=dict(other_by_cond), other_by_metric=dict(other_by_metric.most_common()),
                          by_axis={a: axis.get(a, 0) for a in AXES}, by_alternative=dict(alt.most_common()))
    out["attribution"] = att_out

    # ---------- 5b. answer-format near misses among wrong answers (diagnostic only; scoring is unchanged) ----------
    from scoring.score import to_shape, _close, _parts
    def near_miss(ans, exp):
        e = to_shape(exp); v = (ans or {}).get("value"); rows = (ans or {}).get("rows") or []
        if e and e[0] == "value" and v is not None and len(rows) > 1:
            try:
                if _close(float(v), e[1], 0.001): return "right_value_plus_extra_rows"
            except (TypeError, ValueError): pass
        if e and e[0] == "rows" and rows:
            a = to_shape({"rows": rows})
            if a and set(e[1]) < set(a[1]) and all(_close(a[1][k], e[1][k], 0.001) for k in e[1]): return "right_rows_plus_extra_rows"
        ep, ap = _parts(exp), _parts(ans)
        if ep and ap and _close(ap[0], ep[0], 0.001) and _close(ap[1], ep[1], 0.001) and v is not None and e and e[0] == "value":
            try:
                if _close(-float(v), e[1], 0.001): return "pop_sign_flipped_on_negative_base"
            except (TypeError, ValueError): pass
        return None
    nm = {}
    for t in TAGS:
        fin = {r["run_id"]: r for r in F[t]}
        cnt = collections.Counter(); ex = collections.defaultdict(list)
        for s in S[t]:
            if s["arm"] != "main" or not s.get("wrong"): continue
            k = near_miss(fin[s["run_id"]].get("answer"), qs[s["question_id"]]["expected"])
            if k:
                cnt[(s["condition"], k)] += 1; ex[k].append(s["run_id"])
        nm[t] = dict(counts={f"{c}:{k}": v for (c, k), v in sorted(cnt.items())}, runs={k: sorted(v) for k, v in ex.items()})
    out["format_near_misses"] = dict(
        note="wrong answers whose numbers contain the expected answer but whose shape or sign differs: a scalar question "
             "answered with the right value plus a breakdown (the scorer reads the rows), a top-N answered with extra rows, "
             "or a period-over-period change on a negative base given with the opposite sign while both period values are "
             "right. Diagnostic only; scoring rules are unchanged.", results=nm)

    # ---------- 6. drift ----------
    drift = {}
    for t in TAGS:
        drift[t] = {}
        for arm in DRIFT_ARMS:
            rows = [s for s in S[t] if (s["arm"] == "drift_stale" if arm == "drift_stale" else (s["arm"] == "drift" and f"drift_{s['condition']}" == arm))]
            drift[t][arm] = dict(runs=len(rows), correct_vs_v2=sum(1 for s in rows if s.get(C)),
                                 answers_stale_v1=sum(1 for s in rows if s.get("attribution") == ["stale_v1"]),
                                 agrees_bi_contract_v2=sum(1 for s in rows if s.get("agrees_bi_contract")))
    out["drift"] = drift

    # ---------- 7. run-to-run consistency (3 reps) and cross-model agreement ----------
    cons = {}
    for t in TAGS:
        cons[t] = {}
        for c in CONDS:
            by_q = collections.defaultdict(list)
            for s in main_rows(t, c): by_q[s["question_id"]].append(outcome(s))
            same = sum(1 for v in by_q.values() if len(set(v)) == 1)
            cons[t][c] = dict(questions=len(by_q), all_3_reps_same_outcome=same, pct=pct(same, len(by_q)))
    out["rep_consistency"] = dict(note="outcome = correct, refused, the matched alternative, or other", results=cons)
    cross = {}
    for c in CONDS:
        n = same_all = same_correct = same_wrong = 0
        for q in answerable:
            maj = []
            for t in TAGS:
                oc = collections.Counter(outcome(s) for s in main_rows(t, c) if s["question_id"] == q).most_common()
                maj.append(oc[0][0] if oc and oc[0][1] >= 2 else "no_majority")
            n += 1
            if len(set(maj)) == 1 and maj[0] != "no_majority":
                same_all += 1; same_correct += maj[0] == "correct"; same_wrong += maj[0] != "correct"
        cross[c] = dict(answerable_questions=n, all_3_models_same_majority_outcome=same_all, of_which_correct=same_correct,
                        of_which_same_wrong_definition=same_wrong)
    out["cross_model_agreement"] = cross

    # ---------- 8. usage and cost ----------
    use = {}
    for t in TAGS:
        fin = [r for r in F[t] if not r["harness_failure"]]
        avg = lambda k: round(sum(r.get(k) or 0 for r in fin) / len(fin), 3)
        u = dict(final_runs=len(F[t]), attempts=len(A[t]), avg_turns=avg("num_turns"), avg_sql_calls=avg("sql_calls"),
                 avg_wall_s=avg("wall_s"), total_wall_h_all_attempts=round(sum(r.get("wall_s") or 0 for r in A[t]) / 3600, 2),
                 output_tokens_final_runs=sum((r.get("usage") or {}).get("output_tokens") or 0 for r in F[t]),
                 claude_code_list_price_usd_final_runs=round(sum(r.get("cost_usd") or 0 for r in F[t]), 4),
                 served_by_logged=sorted({h for r in A[t] for h in (r.get("served_by") or [])}))
        if t == "sonnet_5_5":
            u["cost_basis"] = "Claude plan; Claude Code list-price figure (not billed per call)"
            u["cost_usd_all_attempts"] = round(sum(r.get("cost_usd") or 0 for r in A[t]), 4)
        else:
            # a list, not a dict: a retried rate-limited attempt can carry the same (run_id, attempt) as its retry
            logged = [((r["run_id"], r["attempt"], r["status"]), r.get("provider_cost_usd")) for r in A[t]]
            back = {}
            if t == "deepseek_v4_1_flash":
                for r in jl(f"{R}/runs/{t}/generations_backfill.jsonl"):
                    st = next(a["status"] for a in A[t] if a["run_id"] == r["run_id"] and a["attempt"] == r["attempt"] and a.get("provider_cost_usd") is None)
                    back[(r["run_id"], r["attempt"], st)] = r["provider_cost_usd"]
                served = sorted({g.get("provider_name") for f in ("generations_deferred.jsonl", "generations_backfill.jsonl")
                                 for r in jl(f"{R}/runs/{t}/{f}") for g in r.get("generations") or [] if g.get("provider_name")})
                u["served_by_including_deferred_and_backfill"] = served
            else:
                for e in json.load(open(f"{R}/reports/{t}/cost_backfill.json"))["entries"]:
                    back[(e["run_id"], e["attempt"], e["status"])] = e["backfilled_cost_usd"]
            miss = [k for k, v in logged if v is None and back.get(k) is None]
            u["cost_basis"] = "OpenRouter billed total_cost"
            u["billed_logged_usd"] = round(sum(v for _, v in logged if v is not None), 6)
            u["billed_backfilled_usd"] = round(sum(back[k] for k, v in logged if v is None and back.get(k) is not None), 6)
            u["billed_total_usd"] = round(u["billed_logged_usd"] + u["billed_backfilled_usd"], 6)
            u["attempts_cost_still_missing"] = len(miss)
        leak = json.load(open(f"{R}/reports/{t}/leak_test.json"))
        u["leak_test_passed"] = leak.get("passed")
        use[t] = u
    out["usage"] = use

    os.makedirs(f"{R}/reports/final", exist_ok=True)
    json.dump(out, open(f"{R}/reports/final/consolidated.json", "w"), indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
