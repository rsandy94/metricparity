"""Run 3 breakdown + replicate stability. Reads runs/scored.jsonl and runs/runs.jsonl; writes reports/run3_breakdown.json.
Family labels for answers with no catalogued-alternative match come from reading each answer's own `definition_used`
(manual, keyed by question id). They are NOT SQL-verified in run 3 (the same families were SQL-verified in run 2 for q05-q08, q29-q31, q33, q38, q41, q43-q45);
unit-based return rate (q17, q19, q20) and q13/q30 variants are new and unverified."""
import json, collections
S=[json.loads(l) for l in open('runs/scored.jsonl')]
R={r['run_id']:r for r in map(json.loads,open('runs/runs.jsonl'))}
FAMILY={'q05':'net_paid, returns not netted','q06':'net_paid, returns not netted','q07':'net_paid, returns not netted','q08':'net_paid, returns not netted',
 'q13':'AOV order-count variant (unverified)','q17':'return rate on units (unverified)','q19':'return rate on units (unverified)','q20':'return rate on units (unverified)',
 'q29':'new customers = c_first_sales_date_sk','q30':'new customers = c_first_sales_date_sk / first-sale variant','q31':'new customers = c_first_sales_date_sk',
 'q33':'margin on net_paid minus wholesale cost','q38':'active = any purchase in the quarter','q41':'active = any purchase in the quarter',
 'q42':'late = more than 30 days','q44':'late = more than 30 days','q45':'late = more than 30 days'}
wrong=[s for s in S if s['arm']=='main' and s.get('wrong')]
fam=collections.Counter(); bycond=collections.Counter(); rows=[]
for s in wrong:
    att=s['attribution']; bycond[s['condition']]+=1
    lab='catalogued: '+','.join(att) if att!=['other'] else ('uncatalogued: '+FAMILY.get(s['question_id'],'UNLABELLED (needs reading)'))
    if s['condition']!='C0': lab='NOT LABELLED (C1/C2 wrong answer; read individually)'
    fam[lab]+=1; rows.append(dict(run_id=s['run_id'],label=lab))
# replicate stability: per (question, condition) cell, answerable main arm
cells=collections.defaultdict(list)
for s in S:
    if s['arm']=='main' and s['answerable']: cells[(s['question_id'],s['condition'])].append(bool(s.get('correct_0.001')))
stab={c:dict(cells=0,all_correct=0,all_wrong=0,mixed=0) for c in('C0','C1','C2')}
for (q,c),v in cells.items():
    d=stab[c]; d['cells']+=1; k='all_correct' if all(v) else 'all_wrong' if not any(v) else 'mixed'; d[k]+=1
json.dump(dict(wrong_by_condition=dict(bycond),labels=dict(fam),replicate_stability=stab,rows=rows),open('reports/run3_breakdown.json','w'),indent=1)
print(dict(bycond)); [print(n,k) for k,n in fam.most_common()]; print(stab)
