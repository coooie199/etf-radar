"""Reconcile unknown exposure by fund, cash day, report and disclosed-asset reason."""
import json,csv,os
from pathlib import Path
from decimal import Decimal as D
from collections import defaultdict,Counter
from stream_json import iter_array
ROOT=Path(__file__).resolve().parent
def main():
    read=lambda n:json.loads((ROOT/n).read_text(encoding='utf8'))
    full=os.getenv('ETF_HISTORY_FULL_REPORT')=='1'
    history=read('full-report-industry-history.json' if full else 'disclosed-industry-history.json');last=history['snapshots'][-1];day=last['as_of']
    holdings=read('historical-report-industry.json')['holdings_records'];reports={r['document_id']:r for r in holdings}
    byfund=defaultdict(list)
    for r in holdings:byfund[r['etf_code']].append(r)
    names={r['etf_code']:r['name'] for r in read('etf-index-sector-ledger.json')['records']};rows=[]
    for item in iter_array(ROOT/('full-report-industry-trace.json' if full else 'disclosed-industry-trace.json')):
        if item['as_of']!=day:continue
        unknown=defaultdict(lambda:D(0));report_ids=set()
        for d in item['daily']:
            report=reports[d['report_id']];report_ids.add(d['report_id']);known=sum((D(w) for w in d['sector_weights'].values()),D(0));foreign=D(report.get('reported_foreign_weight_pct','0'))/100
            parts={'reported_foreign_holdings':foreign,'reported_stock_industry_unresolved':D(report['reported_stock_weight_pct'])/100-known,
                   'undisclosed_other_assets_and_rounding':1-D(report['reported_stock_weight_pct'])/100-foreign}
            for k,w in parts.items():unknown[k]+=D(d['cash_cny'])*w
        code=item['etf_code'];full=[r for r in byfund[code] if r['economic_date']<=last['baseline_date'] and r['published_date']<last['baseline_date'] and r['coverage_kind']!='quarterly_top10']
        row={'etf_code':code,'name':names.get(code,''),'as_of':day,'unknown_cny':str(sum(unknown.values(),D(0))),**{k:str(unknown[k]) for k in ('reported_foreign_holdings','reported_stock_industry_unresolved','undisclosed_other_assets_and_rounding')},
             'used_reports':';'.join(sorted(report_ids)),'used_periods':';'.join(sorted({reports[i]['economic_date'] for i in report_ids})),
             'used_kinds':';'.join(sorted({reports[i]['coverage_kind'] for i in report_ids})),
             'prior_full_reports':';'.join(r['document_id'] for r in sorted(full,key=lambda r:r['economic_date'])[-2:])}
        rows.append(row)
    rows.sort(key=lambda r:abs(D(r['unknown_cny'])),reverse=True)
    total=sum((D(r['unknown_cny']) for r in rows),D(0));print({'rows':len(rows),'computed':str(total),'expected':last['unknown_flow_cny']},flush=True);assert abs(total-D(last['unknown_flow_cny']))<D('.01')
    for k,v in last['unknown_breakdown'].items():assert abs(sum((D(r[k]) for r in rows),D(0))-D(v['flow_cny']))<D('.01')
    out={'as_of':day,'total_unknown_cny':str(total),'rows':rows,'report_kind_counts':dict(Counter(r['coverage_kind'] for r in holdings))}
    (ROOT/('full-report-unknown-audit.json' if full else 'unknown-exposure-audit.json')).write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    with (ROOT.parent/'reports'/('full-report-unknown-by-etf.csv' if full else 'unknown-exposure-by-etf.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    print({'as_of':day,'unknown_cny':str(total),'kinds':out['report_kind_counts'],'top':rows[:8]})
if __name__=='__main__':main()
