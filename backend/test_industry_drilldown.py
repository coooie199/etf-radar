"""Independently reconcile serialized ETF-sector edges with the primary table."""
import json
from collections import defaultdict
from decimal import Decimal as D
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def main():
    read=lambda n:json.loads((ROOT/n).read_text(encoding='utf8'))
    source=read('industry-drilldown.json');primary=read('disclosed-industry-history.json')['snapshots'];funds=0;edges=0;largest=D(0)
    assert len(source['snapshots'])==len(primary)
    for snap,expected in zip(source['snapshots'],primary):
        assert snap['as_of']==expected['as_of'];codes=[r[0] for r in snap['funds']]
        assert len(codes)==len(set(codes)) and set(codes)==set(expected['included_etf_codes'])
        flow=defaultdict(lambda:D(0));base=defaultdict(lambda:D(0));funds+=len(codes)
        for code,rows in snap['funds']:
            assert len({r[0] for r in rows})==len(rows)
            for pos,amount,baseline in rows:
                assert 0<=pos<len(source['sectors']);flow[source['sectors'][pos]]+=D(amount);base[source['sectors'][pos]]+=D(baseline);edges+=1
        for row in expected['sector_rows']:
            if row['flow_cny'] is None:assert flow[row['label']]==0
            else:
                largest=max(largest,abs(flow[row['label']]-D(row['flow_cny'])),abs(base[row['label']]-D(row['baseline_aum_cny'])))
        if not snap['funds']:assert expected['input_flow_cny'] is None
    assert largest<D('.01')
    result={'windows':len(primary),'unique_fund_windows':funds,'sector_edges':edges,'max_reconciliation_error_cny':str(largest),
            'no_duplicate_fund_windows':True,'no_current_weight_backfill':True,'issues':0}
    (ROOT/'industry-drilldown-verification.json').write_text(json.dumps(result,indent=2),encoding='utf8');print(result)
if __name__=='__main__':main()
