"""Raw-DB cash-flow checks for every acquired report-period snapshot."""
import json,sqlite3
from collections import defaultdict
from decimal import Decimal as D
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def main():
    read=lambda n:json.loads((ROOT/n).read_text(encoding='utf8'))
    history=read('historical-report-industry.json');reports={(r['etf_code'],r['economic_date']):r for r in history['holdings_records']}
    factors={(r['code'],r['effective_date']):D(r['shares_per_old_share']) for r in read('corporate-actions-machine-checked.json')['records']
             if r.get('verification_status','').startswith('issuer_announcement_')}
    db=sqlite3.connect(ROOT/'history.sqlite');max_error=D(0);fund_windows=0
    for snap in history['snapshots']:
        sector=defaultdict(lambda:D(0));total=D(0);unknown=D(0)
        for document in snap['fund_report_details']:
            code=document['etf_code'];day=snap['as_of'];report=reports[(code,day)]
            if report['economic_date']!=day or report['published_date']<=day:raise AssertionError('Publication/economic date semantics lost')
            if report['as_known_at_economic_date']:raise AssertionError('Retrospective disclosure misrepresented as contemporaneous')
            s=dict(db.execute('select date,shares from shares where code=? and date between ? and ?',(code,snap['dates'][0],day)))
            n=dict(db.execute('select date,nav from nav where code=? and date between ? and ?',(code,snap['dates'][0],day)))
            cash=sum(((D(s[d])-D(s[p])*factors.get((code,d),D(1)))*D(n[d]) for p,d in zip(snap['dates'],snap['dates'][1:])),D(0))
            total+=cash;known=D(0);fund_windows+=1
            for stock in report['constituents']:
                if stock['sector']:
                    w=D(stock['net_asset_weight_pct'])/100;sector[stock['sector']]+=cash*w;known+=w
            unknown+=cash*(1-known)
        for row in snap['sector_rows']:
            if row['flow_cny'] is not None:
                error=abs(D(row['flow_cny'])-sector[row['label']]);max_error=max(max_error,error)
                if error>D('.01'):raise AssertionError('Historical sector amount mismatch')
        if abs(total-D(snap['input_total']['flow_cny']))>D('.01') or abs(unknown-D(snap['unknown_classification']['flow_cny']))>D('.01'):raise AssertionError('Historical input or unknown mismatch')
    db.close()
    observation_dates={s['as_of'] for s in read('rolling-radar-5d.json')['snapshots']}
    expected_dates={r['economic_date'] for r in reports.values()} & observation_dates
    if {s['as_of'] for s in history['snapshots']}!=expected_dates:raise AssertionError('Unexpected filled historical dates or out-of-window seed points')
    report=reports.get(('510500','2025-12-31'))
    if report:
        wrapped=next(r for r in report['constituents'] if r['stock_code']=='300604')
        if wrapped['market_value_cny']!='671027501.39' or wrapped['net_asset_weight_pct']!='0.46':raise AssertionError('Cross-page cents extraction regression')
    fixtures=[('515210','2026-03-31','600010','323785243.55','10.12'),('515220','2026-09-30','600256','764232832.12','7.76'),('561010','2025-12-31','300682','1092078.00','0.73')]
    for code,day,stock,value,weight in fixtures:
        item=next(r for r in reports[(code,day)]['constituents'] if r['stock_code']==stock)
        if item['market_value_cny']!=value or item['net_asset_weight_pct']!=weight or not any('\u4e00'<=c<='\u9fff' for c in item['stock_name']):raise AssertionError('Original quarantined report regression')
    result={'reports_checked':len(reports),'fund_windows_raw_db_checked':fund_windows,'historical_points':len(history['snapshots']),
            'max_sector_cash_error_cny':str(max_error),'issues':0,'no_current_weight_backfill':True,
            'no_as_known_pit_claim':True,'quarterly_top10_not_rescaled':True,'original_three_report_fixes_checked':True}
    (ROOT/'historical-report-industry-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(result))

if __name__=='__main__':main()
