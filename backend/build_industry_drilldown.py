"""Exact ETF-sector edges from the existing historical-report calculation.

No allocation by names/current weights; grouping must partition these edges.
"""
import json
from collections import defaultdict
from decimal import Decimal as D
from pathlib import Path
from build_sector_crossborder import SW31_LABELS
ROOT=Path(__file__).resolve().parent
def main():
    read=lambda n:json.loads((ROOT/n).read_text(encoding='utf8'))
    from stream_json import iter_array
    trace=iter_array(ROOT/'disclosed-industry-trace.json');history=read('disclosed-industry-history.json')
    positions={label:i for i,label in enumerate(SW31_LABELS)};days=defaultdict(list);seen=set();edges=0
    sums=defaultdict(lambda:defaultdict(lambda:[D(0),D(0)]))
    for record in trace:
        key=record['as_of'],record['etf_code']
        if key in seen:raise ValueError('Duplicate ETF/window; refusing double count')
        seen.add(key);flow=defaultdict(lambda:D(0));base=defaultdict(lambda:D(0))
        for label,w in record['baseline_sector_weights'].items():base[label]=D(record['baseline_aum_cny'])*D(w)
        for row in record['daily']:
            for label,w in row['sector_weights'].items():flow[label]+=D(row['cash_cny'])*D(w)
        values=[]
        for label in sorted(set(flow)|set(base),key=positions.get):
            values.append([positions[label],str(flow[label]),str(base[label])]);edges+=1
            sums[record['as_of']][label][0]+=flow[label];sums[record['as_of']][label][1]+=base[label]
        days[record['as_of']].append([record['etf_code'],values])
    for snap in history['snapshots']:
        for row in snap['sector_rows']:
            if row['flow_cny'] is not None:
                expected=sums[snap['as_of']][row['label']]
                if abs(expected[0]-D(row['flow_cny']))>D('.01') or abs(expected[1]-D(row['baseline_aum_cny']))>D('.01'):raise ValueError('Sector drill edges do not reconcile')
    out={'sectors':list(SW31_LABELS),'snapshots':[{'as_of':s['as_of'],'funds':days[s['as_of']]} for s in history['snapshots']],
         'fund_columns':['etf_code','sector_edges'],'edge_columns':['sector_position','flow_cny','baseline_aum_cny'],
         'method':'same historical report daily-flow edges as primary industry table; no current-weight fill'}
    payload=json.dumps(out,ensure_ascii=False,separators=(',',':'))
    (ROOT/'industry-drilldown.json').write_text(payload,encoding='utf8')
    (ROOT.parent/'data/generated/industry-drilldown.js').write_text('window.INDUSTRY_DRILLDOWN='+payload+';',encoding='utf8')
    verification={'fund_windows':len(seen),'sector_edges':edges,'windows':len(history['snapshots']),
                  'all_sector_flows_and_baselines_reconciled':True,'duplicate_fund_windows':0,'no_current_weight_backfill':True}
    (ROOT/'industry-drilldown-verification.json').write_text(json.dumps(verification,indent=2),encoding='utf8');print(verification)
if __name__=='__main__':main()
