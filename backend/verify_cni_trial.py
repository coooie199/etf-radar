"""Independent reproducible ten-group arithmetic check of the CNI internal trial."""
import json
import random
import sqlite3
from decimal import Decimal

from build_universe import ROOT

D=Decimal


def main():
    trial=json.loads((ROOT/'cni-flow-trial-2026-12-18.json').read_text(encoding='utf8'))
    groups=[g for g in trial['groups'] if g['candidate_pool_complete']]
    sampled=random.Random(20261218).sample(groups,10)
    db=sqlite3.connect(ROOT/'history.sqlite')
    dates=trial['window']
    actions={(r['code'],r['effective_date']):D(r['shares_per_old_share']) for r in
             json.loads((ROOT/'corporate-actions-machine-checked.json').read_text(encoding='utf8'))['records']
             if r['verification_status'].startswith('issuer_announcement_')}
    checked=[]
    for group in sampled:
        baseline=D(0);ending=D(0);flow=D(0)
        for code in group['eligible_codes']:
            shares={d:D(v) for d,v in db.execute('SELECT date,shares FROM shares WHERE code=? AND date BETWEEN ? AND ?',
                                                  (code,dates[0],dates[-1]))}
            nav={d:D(v) for d,v in db.execute('SELECT date,nav FROM nav WHERE code=? AND date BETWEEN ? AND ?',
                                               (code,dates[0],dates[-1]))}
            baseline+=shares[dates[0]]*nav[dates[0]]
            ending+=shares[dates[-1]]*nav[dates[-1]]
            for previous,current in zip(dates,dates[1:]):
                flow+=(shares[current]-shares[previous]*actions.get((code,current),D(1)))*nav[current]
        raw=json.loads((ROOT/'industry-raw'/'cni-index'/f'{group["index_code"]}.json').read_text(encoding='utf8'))['response']['data']
        positions={name:i for i,name in enumerate(raw['item'])}
        close={r[positions['timestamp']]:D(str(r[positions['close']])) for r in raw['data']}
        returns=close[dates[-1]]/close[dates[0]]-1
        assert baseline==D(group['baseline_aum'])
        assert ending==D(group['end_aum'])
        assert flow==D(group['net_flow_5d'])
        assert returns==D(group['index_return_5d'])
        assert flow/baseline==D(group['flow_ratio'])
        checked.append({'index_code':group['index_code'],'etf_count':len(group['eligible_codes']),
                        'baseline_aum':str(baseline),'net_flow_5d':str(flow),
                        'index_return_5d':str(returns),'status':'exact_match'})
    db.close()
    result={'seed':20261218,'sampled_complete_candidate_pool_groups':len(checked),
            'records':checked,'caution':'Exact arithmetic check of selected candidate-pool groups; it does not verify full-market membership or source NAV truth.'}
    (ROOT/'cni-trial-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({'groups':len(checked),'exact_matches':len(checked)},ensure_ascii=False))


if __name__=='__main__':main()
