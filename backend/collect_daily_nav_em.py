"""Fetch EM NAV only for current exchange share records lacking official SSE NAV."""
import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from urllib.parse import urlencode

from build_universe import ROOT
from exchange_probe import read


def fetch(code,day,out):
    url='https://api.fund.eastmoney.com/f10/lsjz?'+urlencode({
        'fundCode':code,'pageIndex':1,'pageSize':20,'startDate':day,'endDate':day})
    raw=read(url,f'https://fundf10.eastmoney.com/jjjz_{code}.html')
    data=json.loads(raw)
    rows=(data.get('Data') or {}).get('LSJZList')
    if not isinstance(rows,list):raise ValueError('invalid EM NAV response')
    if any(r.get('FSRQ')!=day for r in rows):raise ValueError('NAV date mismatch')
    if len(rows)>1:raise ValueError('duplicate NAV date')
    (out/f'{code}.json').write_text(json.dumps({'url':url,'retrieved_at_utc':datetime.now(timezone.utc).isoformat(),
                                                'sha256':hashlib.sha256(raw.encode('utf8')).hexdigest(),
                                                'response':data},ensure_ascii=False),encoding='utf8')
    if not rows or not rows[0].get('DWJZ'):return {'code':code,'status':'missing'}
    return {'code':code,'status':'ok','row':rows[0],'source':url}


def main():
    p=argparse.ArgumentParser();p.add_argument('--date',required=True)
    p.add_argument('--missing-only',action='store_true',help='keep existing exact-date positive unit NAV; request gaps only')
    args=p.parse_args()
    day=args.date
    sse=json.loads((ROOT/'industry-raw'/f'sse-{day}.json').read_text(encoding='utf8'))['result']
    sz=[r for r in json.loads((ROOT/'szse-shares.json').read_text(encoding='utf8')) if r['date']==day]
    codes={r['SEC_CODE'] for r in sse}|{r['code'].strip() for r in sz}
    official_path=ROOT/'official-nav'/'sse'/f'{day}.json'
    official={r['code'] for r in json.loads(official_path.read_text(encoding='utf8'))['records']
              if r['status']=='accepted'} if official_path.exists() else set()
    cached=set()
    if args.missing_only:
        from decimal import Decimal, InvalidOperation
        for code in codes-official:
            path=ROOT/'fund-history'/f'{code}.json'
            if not path.exists():continue
            for row in json.loads(path.read_text(encoding='utf8')).get('nav_rows',[]):
                try:
                    value=Decimal(str(row.get('DWJZ','')))
                    if row.get('FSRQ')==day and value.is_finite() and value>0:cached.add(code)
                except InvalidOperation:pass
    needed=sorted(codes-official-cached)
    out=ROOT/'supplements'/'daily-nav'/day
    out.mkdir(parents=True,exist_ok=True)
    results=[];errors=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs={pool.submit(fetch,code,day,out):code for code in needed}
        for n,job in enumerate(as_completed(jobs),1):
            try:results.append(job.result())
            except Exception as error:errors.append({'code':jobs[job],'error':str(error)[:180]})
            if n%100==0:print('EM daily NAV',n,'/',len(needed),'errors',len(errors),flush=True)
    conflicts=[];added=[]
    for result in results:
        if result['status']!='ok':continue
        code=result['code'];path=ROOT/'fund-history'/f'{code}.json'
        if path.exists():data=json.loads(path.read_text(encoding='utf8'))
        else:data={'code':code,'nav_sources':[],'nav_rows':[],'events_source':None,'events_rows':[],
                   'split_dates_unconfirmed':[],'events_page_valid':False}
        by_day={r['FSRQ']:r for r in data['nav_rows']}
        if day in by_day and by_day[day].get('DWJZ')!=result['row']['DWJZ']:
            conflicts.append({'code':code,'date':day,'old':by_day[day]['DWJZ'],'new':result['row']['DWJZ']})
            continue
        if day not in by_day:
            data['nav_rows'].append({**result['row'],'source_url':result['source']})
            data['nav_rows'].sort(key=lambda r:r['FSRQ'],reverse=True)
            added.append(code)
        data['nav_sources']=list(dict.fromkeys(data['nav_sources']+[result['source']]))
        data['nav_total_count']=len(data['nav_rows'])
        data['retrieved_at']=datetime.now(timezone.utc).isoformat()
        path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
    summary={'date':day,'exchange_share_codes':len(codes),'official_sse_nav_codes':len(official),
             'existing_exact_date_nav_skipped':len(cached),
             'eastmoney_requested':len(needed),'eastmoney_ok':sum(r['status']=='ok' for r in results),
             'eastmoney_missing':sorted(r['code'] for r in results if r['status']=='missing'),
             'added_to_history':len(added),'conflicts':conflicts,'errors':errors}
    (ROOT/'daily-nav-coverage.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8')
    (out/'coverage.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({k:summary[k] for k in ('exchange_share_codes','official_sse_nav_codes','eastmoney_requested','eastmoney_ok','added_to_history')},ensure_ascii=False))


if __name__=='__main__':main()
