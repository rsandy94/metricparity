"""C2spec vs run-3 C0/C1/C2 on the same questions. q45 was replaced after run 3 (CHANGELOG), so run-3 answers to q45 answer a different question;
the like-for-like table drops q45 for all conditions (44 questions x 3 reps = 132). Also prints the 45-question table as scored. No scoring rules changed."""
import json, collections
S=[json.loads(l) for l in open('runs/scored.jsonl')]
out={}
for label,drop in (('45q_as_scored',set()),('44q_without_q45',{'q45'})):
    t={}
    for c in ('C0','C1','C2spec','C2'):
        rows=[s for s in S if s['arm']=='main' and s['condition']==c and s['answerable'] and s['question_id'] not in drop]
        cells=collections.defaultdict(list)
        for s in rows: cells[s['question_id']].append(bool(s.get('correct_0.001')))
        wrong=[s for s in rows if s.get('wrong')]
        t[c]=dict(runs=len(rows),correct_0_1=sum(1 for s in rows if s.get('correct_0.001')),correct_1=sum(1 for s in rows if s.get('correct_0.01')),correct_5=sum(1 for s in rows if s.get('correct_0.05')),
            agrees_bi_own=sum(1 for s in rows if s.get('agrees_bi_own')),agrees_bi_stress=sum(1 for s in rows if s.get('agrees_bi_stress')),
            wrong=len(wrong),wrong_matching_alt=sum(1 for s in wrong if s['attribution']!=['other']),
            cells_all_correct=sum(all(v) for v in cells.values()),cells_all_wrong=sum(not any(v) for v in cells.values()),cells_mixed=sum(any(v) and not all(v) for v in cells.values()))
    out[label]=t
oos={c:sum(1 for s in S if s['arm']=='main' and s['condition']==c and not s['answerable'] and s.get('correct_refusal')) for c in ('C0','C1','C2spec','C2')}
out['correct_refusals_of_15']=oos
json.dump(out,open('reports/c2spec_compare.json','w'),indent=1); print(json.dumps(out,indent=1))
