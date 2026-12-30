"""Independent chronology, raw-cash and allocation checks for all proxy windows."""
import json,sqlite3,os
from collections import defaultdict
from decimal import Decimal as D
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def main():
    read=lambda n:json.loads((ROOT/n).read_text(encoding='utf8'))
    from stream_json import iter_array
    full=os.getenv('ETF_HISTORY_FULL_REPORT')=='1'
    data=read('full-report-industry-history.json' if full else 'disclosed-industry-history.json');trace=iter_array(ROOT/('full-report-industry-trace.json' if full else 'disclosed-industry-trace.json'));history=read('historical-report-industry.json')
    trace_count=0
    reports={r['document_id']:r for r in history['holdings_records']};byfund=defaultdict(list)
    for r in reports.values():
        if not full or r['coverage_kind'] in ('full_annual','full_semiannual'):byfund[r['etf_code']].append(r)
    factor={(r['code'],r['effective_date']):D(r['shares_per_old_share']) for r in read('corporate-actions-machine-checked.json')['records'] if r.get('verification_status','').startswith('issuer_announcement_')}
    db=sqlite3.connect(ROOT/'history.sqlite');cash={};sectors=defaultdict(lambda:defaultdict(lambda:D(0)));funds=defaultdict(set);max_error=D(0)
    for item in trace:
        trace_count+=1
        code=item['etf_code'];funds[item['as_of']].add(code)
        if code not in cash:
            cash[code]=(dict(db.execute('select date,shares from shares where code=?',(code,))),dict(db.execute('select date,nav from nav where code=?',(code,))))
        shares,nav=cash[code]
        baseline=next(s['baseline_date'] for s in data['snapshots'] if s['as_of']==item['as_of'])
        assert reports[item['baseline_report_id']]['published_date']<baseline
        for r in item['daily']:
            report=reports[r['report_id']];eligible=[h for h in byfund[code] if h['published_date']<r['date'] and h['economic_date']<=r['date']]
            assert report['economic_date']==max(h['economic_date'] for h in eligible)
            assert report['published_date']<r['date'] and r['weight_age_calendar_days']>=0
            expected=(D(shares[r['date']])-D(shares[r['previous_date']])*factor.get((code,r['date']),D(1)))*D(nav[r['date']])
            max_error=max(max_error,abs(expected-D(r['cash_cny'])))
            limit=D(report['reported_stock_weight_pct'])/100
            if limit>1:
                proof=report['above_100_nav_accounting']
                assert D(proof['stock_investment_value_cny'])>0 and D(proof['net_assets_cny'])>0
                assert abs(D(proof['stock_investment_value_cny'])/D(proof['net_assets_cny'])*100-limit*100)<D(len(report['constituents']))*D('.005')+D('.01')
            assert D(0)<=sum(map(D,r['sector_weights'].values()),D(0))<=limit
            for sector,w in r['sector_weights'].items():sectors[item['as_of']][sector]+=expected*D(w)
    for snap in data['snapshots']:
        assert set(snap['included_etf_codes'])==funds[snap['as_of']]
        known=D(0)
        for row in snap['sector_rows']:
            if row['flow_cny'] is not None:
                actual=D(row['flow_cny']);assert abs(actual-sectors[snap['as_of']][row['label']])<D('.01');known+=actual
        if snap['included_etf_count']:
            assert abs(known+D(snap['unknown_flow_cny'])-D(snap['input_flow_cny']))<D('.01')
            for field,total in [('flow_cny','unknown_flow_cny'),('baseline_aum_cny','unknown_baseline_aum_cny')]:
                assert abs(sum((D(v[field]) for v in snap['unknown_breakdown'].values()),D(0))-D(snap[total]))<D('.01')
        else:
            assert snap['input_flow_cny'] is None and snap['unknown_flow_cny'] is None
            assert all(r['flow_cny'] is None for r in snap['sector_rows'])
        assert not snap['strict_daily_pit_ready']
    assert max_error==0 and data['no_current_weight_backfill'] and not data['weight_drift_adjusted']
    result={'windows_checked':len(data['snapshots']),'fund_windows_checked':trace_count,'daily_cash_error_cny':str(max_error),
            'prior_publication_only':True,'no_current_weight_backfill':True,'unknown_not_normalized':True,'strict_daily_pit_completed':0,'issues':0}
    (ROOT/('full-report-industry-verification.json' if full else 'disclosed-industry-verification.json')).write_text(json.dumps(result,indent=2),encoding='utf8');print(result)
if __name__=='__main__':main()
