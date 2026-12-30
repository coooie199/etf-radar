"""Independent raw-cash and serialized current-weight allocation reconciliation."""
import json,sqlite3
from collections import defaultdict
from decimal import Decimal as D
from pathlib import Path
from event_rules import split_factors
ROOT=Path(__file__).resolve().parent
def main():
    read=lambda n:json.loads((ROOT/n).read_text(encoding='utf8'))
    data=read('latest-industry-estimate.json');drill=read('latest-industry-drilldown.json');weights=read('latest-index-weights.json')
    assert data['latest_only'] and data['no_current_weights_backfilled_into_history']
    assert len(drill['snapshots'])==1 and drill['snapshots'][0]['as_of']==data['as_of']
    calendar=read('trading-calendar-secondary.json')['dates'];assert data['dates']==[d for d in calendar if d<=data['as_of']][-6:]
    assert all(w['economic_date']<=data['as_of'] for w in weights['records'])
    db=sqlite3.connect(ROOT/'history.sqlite');factors=split_factors();total=base=D(0);max_error=D(0)
    for f in data['fund_details']:
        s=dict(db.execute('select date,shares from shares where code=? and date between ? and ?',(f['etf_code'],data['baseline_date'],data['as_of'])))
        n=dict(db.execute('select date,nav from nav where code=? and date between ? and ?',(f['etf_code'],data['baseline_date'],data['as_of'])))
        amount=sum(((D(s[d])-D(s[p])*factors.get((f['etf_code'],d),D(1)))*D(n[d]) for p,d in zip(data['dates'],data['dates'][1:])),D(0))
        error=abs(amount-D(f['flow_cny']));max_error=max(max_error,error);assert error==0
        total+=amount;base+=D(s[data['baseline_date']])*D(n[data['baseline_date']])
    db.close();assert total==D(data['input_flow_cny']) and base==D(data['baseline_aum_cny'])
    funds={r['etf_code']:r for r in data['fund_details']};definitions={r['provider']+':'+r['index_code']:r for r in data['index_weight_details']}
    flow=defaultdict(lambda:D(0));aum=defaultdict(lambda:D(0));seen=set()
    for code,edges in drill['snapshots'][0]['funds']:
        assert code not in seen;seen.add(code);f=funds[code];w=definitions[f['index_identity']]
        assert w['weight_date']<=data['as_of']
        for pos,amount,baseline in edges:
            sector=drill['sectors'][pos];weight=D(w['sector_weights_pct'][sector])/100
            assert D(amount)==D(f['flow_cny'])*weight and D(baseline)==D(f['baseline_aum_cny'])*weight
            flow[sector]+=D(amount);aum[sector]+=D(baseline)
    assert len(seen)==data['weighted_etf_count']
    for row in data['sector_rows']:
        if row['flow_cny'] is not None:assert flow[row['label']]==D(row['flow_cny']) and aum[row['label']]==D(row['baseline_aum_cny'])
    assert abs(sum(flow.values(),D(0))+sum((D(r['flow_cny']) for r in data['unknown_breakdown'].values()),D(0))-total)<D('.01')
    result={'as_of':data['as_of'],'ETF_windows_raw_SQL_checked':len(funds),'sector_edges_checked':sum(len(r[1]) for r in drill['snapshots'][0]['funds']),'max_cash_error_cny':str(max_error),'all_sector_flows_and_baselines_reconciled':True,'latest_only_no_industry_history_backfill':True,'issues':0}
    (ROOT/'latest-industry-verification.json').write_text(json.dumps(result,indent=2),encoding='utf8');print(result)
if __name__=='__main__':main()
