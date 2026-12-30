"""Compare the full exchange listing against the daily share roster."""
import json
import sqlite3
from datetime import datetime,timezone
from urllib.parse import urlencode
from build_universe import ROOT,strip
from exchange_probe import read

def main():
    evidence=ROOT/'roster-audit';evidence.mkdir(exist_ok=True)
    records=[];errors=[]
    try:
        page=1;total=None
        while True:
            url='https://fund.szse.cn/api/report/ShowReport/data?'+urlencode({'SHOWTYPE':'JSON','CATALOGID':'1000_lf','TABKEY':'tab1','PAGENO':page,'selectJjlb':'ETF'})
            raw=read(url,'https://fund.szse.cn/')
            (evidence/f'szse-list-{page}.json').write_text(raw,encoding='utf8')
            payload=json.loads(raw)[0]
            if total is None:total=int(payload['metadata']['recordcount'])
            for r in payload['data']:
                records.append({'code':strip(r['sys_key']),'name':strip(r['jjjcurl']),
                                'exchange':'SZSE','listed':r['ssrq'],'source':url})
            if page>=int(payload['metadata']['pagecount']):break
            page+=1
        if len(records)!=total or len({r['code'] for r in records})!=total:
            raise ValueError('SZSE pagination count or duplicate mismatch')
    except Exception as error:errors.append({'source':'SZSE listing','error':str(error)})
    universe=json.loads((ROOT/'universe.json').read_text(encoding='utf8'))
    known={r['code'] for r in universe['universe']}
    db=sqlite3.connect(ROOT/'history.sqlite')
    daily={r[0] for r in db.execute('SELECT code FROM shares WHERE date=?',(universe['as_of'],))}
    db.close()
    report={'observed_at_utc':datetime.now(timezone.utc).isoformat(),
            'daily_share_as_of':universe['as_of'],'daily_share_codes':len(daily),
            'szse_listing_codes':len(records),'listing_absent_from_project':[r for r in records if r['code'] not in known],
            'listed_without_latest_share':[r for r in records if r['code'] not in daily],
            'records':records,'errors':errors,
            'coverage_status':'incomplete_sse_full_listing_still_required',
            'note':'Listing and share availability are different sets. Do not claim full-market coverage from daily share records alone. The claimed Sina 1746 count is not yet independently identified.'}
    (ROOT/'etf-roster-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({'daily_share_codes':len(daily),'szse_listing_codes':len(records),
                      'absent_from_project':len(report['listing_absent_from_project']),
                      'listed_without_share':len(report['listed_without_latest_share']),
                      'errors':errors},ensure_ascii=True))

if __name__=='__main__':main()
