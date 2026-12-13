"""SQL-verify the run-3 wrong answers that match no catalogued alternative (40 C0 answers) and the 2 C1 misses on q08.

Diagnostic only: changes no score, question, catalog entry or ground truth. No model is run.
For each family, a reference query is computed on the run DB (repaired date_dim; calendar periods from d_date) and compared
with every submitted answer in that family (relative 1e-6; multi-row answers compared by key after normalisation).
Usage: python scoring/verify_run3_uncatalogued.py <run.duckdb>   -> writes reports/run3_verification.json
"""
import json, sys, duckdb
con = duckdb.connect(sys.argv[1], read_only=True)
def q(s): return con.execute(s).fetchall()
SALES = """(select 'store' ch, ss_sold_date_sk sd, ss_ticket_number o, ss_item_sk i, ss_customer_sk c, ss_net_paid np, ss_ext_sales_price g, ss_ext_wholesale_cost w, ss_quantity qty, null::int shd from store_sales
 union all select 'catalog', cs_sold_date_sk, cs_order_number, cs_item_sk, cs_bill_customer_sk, cs_net_paid, cs_ext_sales_price, cs_ext_wholesale_cost, cs_quantity, cs_ship_date_sk from catalog_sales
 union all select 'web', ws_sold_date_sk, ws_order_number, ws_item_sk, ws_bill_customer_sk, ws_net_paid, ws_ext_sales_price, ws_ext_wholesale_cost, ws_quantity, ws_ship_date_sk from web_sales)"""
RET = """(select sr_returned_date_sk rd, sr_return_quantity rq from store_returns union all select cr_returned_date_sk, cr_return_quantity from catalog_returns union all select wr_returned_date_sk, wr_return_quantity from web_returns)"""
S = f"(select s.*, d.d_date dt from {SALES} s join date_dim d on d.d_date_sk=s.sd)"
Q = {1: ('2002-01-01', '2002-03-31'), 2: ('2002-04-01', '2002-06-30'), 3: ('2002-07-01', '2002-09-30'), 4: ('2002-10-01', '2002-12-31')}
f = lambda x: float(x)
pct = lambda a, b: (b / a - 1) * 100
ref = {}
# net_paid, returns not netted (A2 + A3)
ref['q05'] = f(q(f"select sum(np) from {S} where dt between '2002-04-01' and '2002-06-30'")[0][0])
ref['q06'] = {k: f(v) for k, v in q(f"select ch,sum(np) from {S} where year(dt)=2001 group by 1")}
ref['q07'] = {k: f(v) for k, v in q(f"select i_category,sum(np) v from {S} s join item on i_item_sk=s.i where dt between '2001-10-01' and '2001-12-31' group by 1 order by v desc limit 3")}
a, b = q(f"select sum(np) filter (where year(dt)=2001), sum(np) filter (where year(dt)=2002) from {S}")[0]; ref['q08_C0'] = pct(f(a), f(b))
# return rate on units, returns by return date
def unit(a, b): return q(f"select (select sum(rq) from {RET} r join date_dim d on d.d_date_sk=r.rd where d.d_date between '{a}' and '{b}')*100.0/(select sum(qty) from {S} where dt between '{a}' and '{b}')")[0][0]
ref['q17'] = unit('2001-01-01', '2001-12-31')
ref['q19'] = {f'2002-Q{k}': unit(*v) for k, v in Q.items()}
ref['q20'] = pct(unit(*Q[3]), unit(*Q[4]))
# new customers = customer.c_first_sales_date_sk (vs true first purchase in the facts)
FS = "(select c_customer_sk, d_date dt from customer join date_dim on d_date_sk=c_first_sales_date_sk)"
ref['q29'] = q(f"select count(*) from {FS} where year(dt)=2002")[0][0]
ref['q30'] = {f'2002-Q{k}': v for k, v in q(f"select quarter(dt),count(*) from {FS} where year(dt)=2002 group by 1")}
a, b = q(f"select count(*) filter (where year(dt)=2001), count(*) filter (where year(dt)=2002) from {FS}")[0]; ref['q31'] = pct(a, b)
FP = f"(select c, min(dt) dt from {S} where c is not null group by c)"
info = {'q29_true_first_purchase_2002': q(f"select count(*) from {FP} where year(dt)=2002")[0][0],
        'q30_true_first_purchase_by_quarter': {f'2002-Q{k}': v for k, v in q(f"select quarter(dt),count(*) from {FP} where year(dt)=2002 group by 1 order by 1")}}
# margin = (net_paid - wholesale) / net_paid
ref['q33'] = {k: v for k, v in q(f"select ch,(sum(np)-sum(w))/sum(np)*100 from {S} where dt between '2002-01-01' and '2002-03-31' group by 1")}
# active = any purchase in the calendar quarter
a3 = q(f"select count(distinct c) from {S} where dt between '{Q[3][0]}' and '{Q[3][1]}'")[0][0]
a4 = q(f"select count(distinct c) from {S} where dt between '{Q[4][0]}' and '{Q[4][1]}'")[0][0]
ref['q38'] = a3; ref['q41'] = pct(a3, a4)
# late = more than 30 days (catalog + web, both dates known)
L = f"(select s.*, d2.d_date shdt from {S} s join date_dim d2 on d2.d_date_sk=s.shd where ch<>'store')"
lr = lambda w: q(f"select avg(case when shdt-dt>30 then 100.0 else 0 end) from {L} where {w}")[0][0]
ref['q42'] = lr("year(dt)=2002")
ref['q44'] = {k: v for k, v in q(f"select i_category, avg(case when shdt-dt>30 then 100.0 else 0 end) v from {L} s join item on i_item_sk=s.i where year(dt)=2001 and i_category is not null group by 1 order by v desc limit 3")}
ref['q45'] = pct(lr(f"dt between '{Q[3][0]}' and '{Q[3][1]}'"), lr(f"dt between '{Q[4][0]}' and '{Q[4][1]}'"))
# AOV with order numbers pooled across channels (cross-channel key collision, A7)
ref['q13'] = f(q(f"select sum(np)/count(distinct o) from {S} where year(dt)=2002")[0][0])
# q08 C1: canonical net revenue but returns dropped where the matched sale line has NULL ext_sales_price (row-wise g - r)
NR = """with u as (
select d_year y, ss_ext_sales_price g, r.a ret from store_sales join date_dim on d_date_sk=ss_sold_date_sk left join (select sr_ticket_number t, sr_item_sk i, sum(sr_return_amt) a from store_returns group by 1,2) r on r.t=ss_ticket_number and r.i=ss_item_sk
union all select d_year, cs_ext_sales_price, r.a from catalog_sales join date_dim on d_date_sk=cs_sold_date_sk left join (select cr_order_number t, cr_item_sk i, sum(cr_return_amount) a from catalog_returns group by 1,2) r on r.t=cs_order_number and r.i=cs_item_sk
union all select d_year, ws_ext_sales_price, r.a from web_sales join date_dim on d_date_sk=ws_sold_date_sk left join (select wr_order_number t, wr_item_sk i, sum(wr_return_amt) a from web_returns group by 1,2) r on r.t=ws_order_number and r.i=ws_item_sk)
select y, sum(g)-sum(coalesce(ret,0)) canonical, sum(g-coalesce(ret,0)) rowwise, sum(case when g is null then ret end) ret_on_null_price, count(*) filter (where g is null and ret is not null) n_lines
from u where y in (2001,2002) group by y order by y"""
nr = q(NR)
ref['q08_C1'] = pct(f(nr[0][2]), f(nr[1][2]))
info['q08_C1'] = {str(y): dict(canonical=f(c), rowwise=f(r), returns_on_null_price_lines=f(x), lines=n) for y, c, r, x, n in nr}
info['q08_C1']['canonical_pct_change'] = pct(f(nr[0][1]), f(nr[1][1]))

FAMILY = {'q05': 'net_paid, returns not netted (A2+A3)', 'q06': 'net_paid, returns not netted (A2+A3)', 'q07': 'net_paid, returns not netted (A2+A3)', 'q08': 'net_paid, returns not netted (A2+A3)',
          'q13': 'AOV with order numbers pooled across channels (A7)', 'q17': 'return rate on units, by return period', 'q19': 'return rate on units, by return period', 'q20': 'return rate on units, by return period',
          'q29': 'new = customer.c_first_sales_date_sk', 'q30': 'new = customer.c_first_sales_date_sk', 'q31': 'new = customer.c_first_sales_date_sk',
          'q33': 'margin on net_paid minus wholesale cost (A3)', 'q38': 'active = any purchase in the quarter (A6)', 'q41': 'active = any purchase in the quarter (A6)',
          'q42': 'late = more than 30 days', 'q44': 'late = more than 30 days', 'q45': 'late = more than 30 days'}
norm = lambda k: str(k).strip().lower()
def match(ans, r):
    if isinstance(r, dict):
        rows = ans.get('rows') or []
        got = {norm(x['key']): x['value'] for x in rows}; exp = {norm(k): float(v) for k, v in r.items()}
        return set(got) == set(exp) and all(abs(got[k] - exp[k]) <= 1e-6 * max(1, abs(exp[k])) for k in exp)
    v = ans.get('value'); return v is not None and abs(v - float(r)) <= 1e-6 * max(1, abs(float(r)))
SC = [json.loads(l) for l in open('runs/scored.jsonl')]
R = {r['run_id']: r for r in map(json.loads, open('runs/runs.jsonl'))}
out = []
for s in SC:
    if s['arm'] != 'main' or not s.get('wrong'): continue
    if s['condition'] == 'C0' and s['attribution'] == ['other']: key = s['question_id'] if s['question_id'] != 'q08' else 'q08_C0'
    elif s['condition'] == 'C1' and s['question_id'] == 'q08': key = 'q08_C1'
    else: continue
    out.append(dict(run_id=s['run_id'], family=FAMILY.get(s['question_id']) if key != 'q08_C1' else 'canonical net revenue, returns on NULL-price lines dropped (A8)',
                    matches_reference=match(R[s['run_id']]['answer'], ref[key]), stated_definition=R[s['run_id']]['answer']['definition_used']))
res = dict(n=len(out), n_verified=sum(o['matches_reference'] for o in out), rows=out, info=info,
           reference={k: v for k, v in ref.items()})
json.dump(res, open('reports/run3_verification.json', 'w'), indent=1, default=str)
print(res['n'], 'answers;', res['n_verified'], 'reproduced exactly by the family reference query')
for o in out:
    if not o['matches_reference']: print('NOT REPRODUCED', o['run_id'])
print(json.dumps(info, indent=1, default=str))
