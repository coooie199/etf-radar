"""Independently recompute every plotted latest-date group from raw SQLite rows."""
import json
import sqlite3
from decimal import Decimal
from pathlib import Path

ROOT=Path(__file__).resolve().parent
D=Decimal
FIELDS=('net_flow_cny','baseline_aum_cny','end_aum_cny','flow_ratio_pct','index_return_pct')


def main():
    radar=json.loads((ROOT/'rolling-radar-5d.json').read_text(encoding='utf8'))
    latest=radar['snapshots'][-1]
    days=latest['dates']
    actions={(r['code'],r['effective_date']):D(r['shares_per_old_share']) for r in
             json.loads((ROOT/'corporate-actions-machine-checked.json').read_text(encoding='utf8'))['records']
             if r.get('verification_status').startswith('issuer_announcement_')}
    db=sqlite3.connect(ROOT/'history.sqlite')
    worst={name:D(0) for name in FIELDS}
    issues=[]
    verified=0
    for group in latest['groups']:
        if not group['complete']:continue
        amount=baseline=ending=D(0)
        for code in group['member_codes']:
            s={day:D(value) for day,value in db.execute(
                'SELECT date,shares FROM shares WHERE code=? AND date BETWEEN ? AND ?', (code,days[0],days[-1]))}
            n={day:D(value) for day,value in db.execute(
                'SELECT date,nav FROM nav WHERE code=? AND date BETWEEN ? AND ?', (code,days[0],days[-1]))}
            baseline+=s[days[0]]*n[days[0]]
            ending+=s[days[-1]]*n[days[-1]]
            for before,day in zip(days,days[1:]):
                amount+=(s[day]-s[before]*actions.get((code,day),D(1)))*n[day]
        if group['index_provider']=='CSI':
            points={day:D(close) for day,close in db.execute(
                'SELECT date,close FROM idx WHERE code=? AND date IN (?,?)',
                (group['index_code'],days[0],days[-1]))}
        else:
            raw=json.loads((ROOT/'industry-raw'/'cni-index'/f'{group["index_code"]}.json').read_text(encoding='utf8'))['response']['data']
            pos={key:i for i,key in enumerate(raw['item'])}
            points={r[pos['timestamp']]:D(str(r[pos['close']])) for r in raw['data']
                    if r[pos['timestamp']] in (days[0],days[-1])}
        actual={'net_flow_cny':amount,'baseline_aum_cny':baseline,'end_aum_cny':ending,
                'flow_ratio_pct':amount/baseline*100,
                'index_return_pct':(points[days[-1]]/points[days[0]]-1)*100}
        for name,expected in actual.items():
            error=abs(D(str(group[name]))-expected)
            worst[name]=max(worst[name],error)
            threshold=D('0.01') if name.endswith('_cny') else D('0.00000001')
            if error>threshold:issues.append({'index_code':group['index_code'],'field':name,'error':str(error)})
        verified+=1
    db.close()
    result={'as_of':latest['as_of'],'verified_groups':verified,'max_serialization_error':{k:str(v) for k,v in worst.items()},
            'thresholds':{'cny':'0.01 CNY','percent':'0.00000001 percentage points'},
            'issues':issues,'note':'Independent arithmetic recheck of every plotted group; source truth and mapping validity are separate audits.'}
    (ROOT/'rolling-latest-precision-audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({'verified':verified,'issues':len(issues),'max_errors':result['max_serialization_error']},ensure_ascii=False))
    if issues:raise SystemExit(1)


if __name__=='__main__':main()
