"""Run-to-run stability: questions whose text does not mention a quarter should be unaffected
by the date_dim repair, so any change between run 1 and run 2 on them is sampling noise."""
import json
qs={q['id']:q for q in map(json.loads,open('questions/pilot.jsonl'))}
def load(p): return {s['run_id']:s for s in map(json.loads,open(p)) if s['arm']=='main' and s['answerable']}
s1=load('runs/pilot1/scored.jsonl'); s2=load('runs/scored.jsonl')
qish=lambda q: any(m in q['text'] for m in ('Q1','Q2','Q3','Q4','quarter'))
out={}
for c in ('C0','C1','C2'):
    ids=[r for r in s1 if r.split('__')[1]==c and not qish(qs[r[:3]])]
    flips=[r for r in ids if s1[r].get('correct_0.001')!=s2[r].get('correct_0.001')]
    out[c]={'runs_compared':len(ids),'correctness_flips':flips}
r1={r['run_id']:r for r in map(json.loads,open('runs/pilot1/runs.jsonl'))}
r2={r['run_id']:r for r in map(json.loads,open('runs/runs.jsonl'))}
k=lambda a:json.dumps({x:a.get(x) for x in('value','rows')},sort_keys=True)
ids=[i for i,a in r1.items() if qs[i[:3]]['answerable'] and not qish(qs[i[:3]]) and i in r2]
out['identical_answers']=sum(k(r1[i]['answer'])==k(r2[i]['answer']) for i in ids)
out['compared_answers']=len(ids)
json.dump(out,open('reports/run_to_run_noise.json','w'),indent=1); print(out)
