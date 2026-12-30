"""Cross-check index totals, calendar windows and independent sector returns."""
import json
from decimal import Decimal as D
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def main():
    read=lambda n:json.loads((ROOT/n).read_text(encoding='utf8'))
    radar=read('rolling-radar-5d.json')['snapshots'];etf={s['as_of']:s for s in read('rolling-etf-flows.json')['snapshots']}
    calendar=read('trading-calendar-secondary.json')['dates'];calendar_pos={d:i for i,d in enumerate(calendar)}
    enhanced={r['etf_code'] for r in read('etf-index-sector-ledger.json')['records'] if r['relation_type']=='enhanced_benchmark'}
    for s in radar:
        i=calendar_pos[s['as_of']];assert s['dates']==calendar[i-5:i+1]
        assert all(not (set(g['member_codes']) & enhanced) for g in s['groups'])
    sample=next(s for s in reversed(radar) if any(g['complete'] for g in s['groups']))
    funds={r[0]:r for r in etf[sample['as_of']]['rows']};max_error=D(0);checked=0
    for group in [g for g in sample['groups'] if g['complete']][:10]:
        members=[funds[c] for c in group['member_codes']]
        for field,pos in [('net_flow_cny',1),('baseline_aum_cny',2),('end_aum_cny',3)]:
            error=abs(sum((D(str(r[pos])) for r in members),D(0))-D(str(group[field])));max_error=max(max_error,error);assert error<D('.01')
        checked+=1
    history=read('disclosed-industry-history.json');prices={r['sector']:r for r in read('sw-industry-price-history.json')['records']};returns=0
    for snap in history['snapshots']:
        for row in snap['sector_rows']:
            values=prices[row['label']]['prices']
            if snap['baseline_date'] in values and snap['as_of'] in values:
                expected=(D(values[snap['as_of']])/D(values[snap['baseline_date']])-1)*100
                assert D(row['index_return_pct'])==expected;returns+=1
            else:assert row['index_return_pct'] is None
    last=radar[-1]
    if last['as_of']=='2026-12-24':
        assert last['dates'][0]=='2026-12-17' and '2026-12-23' in last['dates']
    result={'calendar_windows_checked':len(radar),'index_groups_reconciled':checked,'max_index_vs_etf_error_cny':str(max_error),
            'sector_returns_recomputed':returns,'last_usable_date':sample['as_of'],'no_enhanced_benchmark_pooling':True,'issues':0}
    (ROOT/'two-view-verification.json').write_text(json.dumps(result,indent=2),encoding='utf8');print(result)
if __name__=='__main__':main()
