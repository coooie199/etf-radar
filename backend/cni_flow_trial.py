"""Auditable five-day fund flows for reviewed CNI candidates; internal only."""
import json
import sqlite3
from collections import defaultdict
from decimal import Decimal

from build_universe import ROOT

D = Decimal


def main():
    reviewed=json.loads((ROOT/'cni-reviewed-candidates.json').read_text(encoding='utf8'))
    dates=reviewed['window'];base,end=dates[0],dates[-1]
    actions={(r['code'],r['effective_date']):D(r['shares_per_old_share']) for r in
             json.loads((ROOT/'corporate-actions-machine-checked.json').read_text(encoding='utf8'))['records']
             if r['verification_status'].startswith('issuer_announcement_')}
    db=sqlite3.connect(ROOT/'history.sqlite')
    etfs=[];groups=defaultdict(list)
    for candidate in reviewed['records']:
        code,index=candidate['etf_code'],candidate['index_code']
        if not candidate['five_day_candidate_eligible']:
            groups[index].append({'etf_code':code,'eligible':False})
            continue
        rows={r[0]:(D(r[1]),D(r[2])) for r in db.execute(
            'SELECT s.date,s.shares,n.nav FROM shares s JOIN nav n ON s.code=n.code AND s.date=n.date '
            'WHERE s.code=? AND s.date BETWEEN ? AND ?',(code,base,end))}
        if any(day not in rows for day in dates):
            raise ValueError(f'{code} eligibility record is inconsistent')
        daily=[]
        for before,day in zip(dates,dates[1:]):
            factor=actions.get((code,day),D(1))
            flow=(rows[day][0]-rows[before][0]*factor)*rows[day][1]
            daily.append({'date':day,'previous_shares':str(rows[before][0]),
                          'shares':str(rows[day][0]),'split_factor':str(factor),
                          'nav':str(rows[day][1]),'net_flow':str(flow)})
        entry={'etf_code':code,'index_code':index,'evidence_tier':candidate['evidence_tier'],
               'baseline_aum':str(rows[base][0]*rows[base][1]),
               'end_aum':str(rows[end][0]*rows[end][1]),
               'net_flow_5d':str(sum((D(r['net_flow']) for r in daily),D(0))),
               'daily':daily}
        etfs.append(entry);groups[index].append({'etf_code':code,'eligible':True,'entry':entry})
    aggregates=[]
    for index,members in sorted(groups.items()):
        path=ROOT/'industry-raw'/'cni-index'/f'{index}.json'
        raw=json.loads(path.read_text(encoding='utf8'))['response']['data']
        positions={name:i for i,name in enumerate(raw['item'])}
        points={r[positions['timestamp']]:D(str(r[positions['close']])) for r in raw['data']}
        valid=[m['entry'] for m in members if m['eligible']]
        if not valid:continue
        flow=sum((D(e['net_flow_5d']) for e in valid),D(0))
        baseline=sum((D(e['baseline_aum']) for e in valid),D(0))
        ending=sum((D(e['end_aum']) for e in valid),D(0))
        pool_complete=all(m['eligible'] for m in members)
        aggregates.append({'index_code':index,'member_codes':[m['etf_code'] for m in members],
                           'eligible_codes':[e['etf_code'] for e in valid],
                           'candidate_pool_complete':pool_complete,
                           'index_return_5d':str(points[end]/points[base]-1),
                           'net_flow_5d':str(flow),'baseline_aum':str(baseline),
                           'end_aum':str(ending),'flow_ratio':str(flow/baseline) if baseline else None})
    db.close()
    out={'status':'partial_internal','window':dates,
         'scope':'Only 233 reviewed CNI candidates; full ETF membership of each index remains unproved.',
         'summary':{'etfs_calculated':len(etfs),'index_groups_with_calculated_etfs':len(aggregates),
                    'candidate_pool_complete_groups':sum(g['candidate_pool_complete'] for g in aggregates)},
         'etfs':etfs,'groups':aggregates}
    (ROOT/'cni-flow-trial-2026-12-18.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(out['summary'],ensure_ascii=False))


if __name__=='__main__':main()
