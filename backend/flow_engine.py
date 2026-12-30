import json, sqlite3
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent
D = Decimal

def calculate(as_of='2026-12-18', days=5):
    db = sqlite3.connect(ROOT/'history.sqlite')
    dates = [r[0] for r in db.execute('SELECT DISTINCT date FROM shares WHERE date<=? ORDER BY date DESC LIMIT ?', (as_of, days+1))][::-1]
    if len(dates) != days+1 or dates[-1] != as_of:
        raise ValueError('交易日窗口不足或观察日没有份额')
    baseline=dates[0]
    mappings=json.loads((ROOT/'official-mappings.json').read_text(encoding='utf8'))['records']
    events={(r['code'],r['effective_date']):D(r['shares_per_old_share']) for r in json.loads((ROOT/'corporate-actions-machine-checked.json').read_text(encoding='utf8'))['records'] if r['verification_status'].startswith('issuer_announcement_')}
    changes=defaultdict(list)
    for r in json.loads((ROOT/'verified-mapping-changes.json').read_text(encoding='utf8'))['records']:
        changes[r['etf_code']].append(r['effective_date'])
    groups=defaultdict(list)
    for m in mappings:
        if m['index_metadata'].get('assetsClassify')=='股票': groups[m['official_index_code']].append(m)
    output=[]
    for idx,members in groups.items():
        missing=[];flows=D(0);base_aum=D(0);end_aum=D(0);valid=[]
        points={r[0]:D(r[1]) for r in db.execute('SELECT date,close FROM idx WHERE code=? AND date IN (?,?)',(idx,baseline,as_of))}
        if baseline not in points or as_of not in points:missing.append('index_point')
        for m in members:
            code=m['code']
            if any(baseline < x <= as_of for x in changes[code]):missing.append(f'{code}:mapping_change');continue
            rows={r[0]:(D(r[1]),D(r[2])) for r in db.execute('SELECT s.date,s.shares,n.nav FROM shares s JOIN nav n ON s.code=n.code AND s.date=n.date WHERE s.code=? AND s.date BETWEEN ? AND ?', (code,baseline,as_of))}
            if any(x not in rows for x in dates):missing.append(f'{code}:share_or_nav');continue
            base_aum+=rows[baseline][0]*rows[baseline][1]
            end_aum+=rows[as_of][0]*rows[as_of][1]
            for prev,day in zip(dates,dates[1:]):
                flows+=(rows[day][0]-rows[prev][0]*events.get((code,day),D(1)))*rows[day][1]
            valid.append(code)
        if not valid:continue
        complete=not missing
        output.append({'index_code':idx,'index_name':members[0]['index_name'],'index_return_5d':float(points[as_of]/points[baseline]-1) if len(points)==2 else None,'net_flow_5d':float(flows),'baseline_aum':float(base_aum),'end_aum':float(end_aum),'flow_ratio':float(flows/base_aum) if base_aum else None,'member_count':len(members),'member_codes':valid,'complete':complete,'missing_reasons':missing})
    db.close()
    return {'as_of':as_of,'baseline_date':baseline,'window_dates':dates[1:],'status':'partial_internal','groups':output,'summary':{'groups_total':len(output),'groups_complete':sum(x['complete'] for x in output),'groups_incomplete':sum(not x['complete'] for x in output)}}

if __name__=='__main__':
    result=calculate()
    path=ROOT/'flow-sample-2026-12-18.json'
    path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(result['summary'])
