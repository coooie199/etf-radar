"""Separate relationship evidence gaps from NAV lag and unverified trading status."""
import csv,json,sqlite3
from collections import Counter
from pathlib import Path
from fund_status import delist_dates
ROOT=Path(__file__).resolve().parent

def main():
    read=lambda name:json.loads((ROOT/name).read_text(encoding='utf8'))
    ledger=read('etf-index-sector-ledger.json');by_code={r['etf_code']:r for r in ledger['records']}
    with (ROOT/'mapping-evidence/pending-232-baseline.csv').open(encoding='utf-8-sig') as f:baseline=list(csv.DictReader(f))
    db=sqlite3.connect(ROOT/'history.sqlite')
    as_of=db.execute('select max(date) from shares').fetchone()[0]
    shares=dict(db.execute('select code,max(date) from shares where date<=? group by code',(as_of,)))
    nav=dict(db.execute('select code,max(date) from nav where date<=? group by code',(as_of,)))
    db.close();delisted=delist_dates();records=[]
    for prior in baseline:
        code=prior['etf_code'];fund=by_code[code];typ=fund.get('fund_type') or ''
        if fund['verification_status']=='verified':reason='resolved_current_relationship_history_separate'
        elif '海外' in typ:reason='offshore_provider_or_issuer_evidence_pending'
        elif '固收' in typ:reason='bond_index_provider_evidence_pending'
        elif '其他' in typ:reason='commodity_target_identity_pending_not_sw_industry'
        else:reason='domestic_provider_or_issuer_evidence_pending'
        events={}
        for folder in ('lists','mapping-all-lists','unmapped-all-lists','unmapped-legal-lists'):
            path=ROOT/'announcement-evidence'/folder/f'{code}.json'
            if not path.exists():continue
            for row in json.loads(path.read_text(encoding='utf8')).get('records',[]):
                if row.get('PUBLISHDATE','')[:10]>as_of:continue
                if any(k in row.get('TITLE','') for k in ('停牌','复牌','终止上市')):
                    events[row['ID']]={'title':row['TITLE'],'date':row['PUBLISHDATE'][:10],
                                      'source':f'https://pdf.dfcfw.com/pdf/H2_{row["ID"]}_1.pdf'}
        latest_events=sorted(events.values(),key=lambda r:r['date'],reverse=True)[:3]
        records.append({'etf_code':code,'name':fund['name'],'verification_status':fund['verification_status'],
                        'index_code':fund['index_code'],'index_name':fund['index_name'],'mapping_source':fund['mapping_source'],
                        'reason':reason,'last_shares_date':shares.get(code),'last_nav_date':nav.get(code),
                        'lifecycle_status':'delisted' if as_of>=delisted.get(code,'9999') else 'no_confirmed_delisting_in_local_event_registry',
                        'trading_status':'not_verified_no_inference_from_mapping_or_shares',
                        'announcement_title_candidates':latest_events,
                        'note':'份额披露、二级市场交易状态、申赎开放状态和指数映射证据是不同事项；公告标题只用于复核导航，不自动判定现时停牌。'})
    result={'as_of':as_of,'baseline_count':len(records),'status_counts':dict(Counter(r['verification_status'] for r in records)),
            'latest_shares_available':sum(r['last_shares_date']==as_of for r in records),
            'reasons':dict(Counter(r['reason'] for r in records)),'records':records}
    (ROOT/'mapping-queue-audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    fields=['etf_code','name','verification_status','index_code','index_name','reason','last_shares_date','last_nav_date','lifecycle_status','trading_status','mapping_source']
    with (ROOT.parent/'reports/mapping-232-review.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');writer.writeheader();writer.writerows(records)
    print(json.dumps({k:v for k,v in result.items() if k!='records'}))

if __name__=='__main__':main()
