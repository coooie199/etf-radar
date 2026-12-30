"""Capture exchange-published prior-day ETF NAV from current SSE PCF basic info."""
import argparse
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from urllib.parse import urlencode

from build_universe import ROOT
from exchange_probe import read

SQL_ID='COMMON_SSE_CP_JJLB_ETFJJGK_GGSGSHQD_JBXX_C'
OUT=ROOT/'official-nav'/'sse'
OUT.mkdir(parents=True,exist_ok=True)


def one(code,expected):
    url='https://query.sse.com.cn/commonQuery.do?'+urlencode({
        'isPagination':'false','sqlId':SQL_ID,'FUNDID2':code})
    data=json.loads(read(url,'https://etf.sse.com.cn/fundlist/funddetail/index.shtml'))
    rows=data.get('result')
    if not isinstance(rows,list) or len(rows)>1:raise ValueError('unexpected SSE PCF structure')
    if not rows:return {'code':code,'status':'no_pcf'}
    row=rows[0]
    source_date=row.get('PRE_TRADING_DAY')
    trade_date=row.get('TRADING_DAY')
    value=re.sub(r'[^0-9.]','',str(row.get('NAV') or ''))
    if row.get('TRADE_CODE')!=code:raise ValueError('ETF code mismatch')
    if not re.fullmatch(r'\d{8}',source_date or ''):raise ValueError('missing NAV valuation date')
    if not value or float(value)<=0:raise ValueError('invalid NAV')
    date=f'{source_date[:4]}-{source_date[4:6]}-{source_date[6:]}'
    if date!=expected:return {'code':code,'status':'stale_pcf','valuation_date':date}
    if not trade_date or trade_date<=source_date:raise ValueError('PCF trading date not after NAV date')
    return {'code':code,'date':date,'nav':value,'source':'SSE_PCF_PRIOR_DAY_NAV',
            'source_url':url,'trading_day':trade_date,'retrieved_at_utc':datetime.now(timezone.utc).isoformat(),
            'status':'accepted'}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--expected-nav-date',required=True)
    parser.add_argument('--limit',type=int)
    parser.add_argument('--missing-only',action='store_true')
    args=parser.parse_args()
    codes=sorted(r['code'] for r in json.loads((ROOT/'universe.json').read_text(encoding='utf8'))['universe']
                 if r['exchange']=='SSE' and r.get('active_latest',True))
    cached=OUT/f'{args.expected_nav_date}.json'
    if args.missing_only and cached.exists():
        accepted={r['code'] for r in json.loads(cached.read_text(encoding='utf8'))['records'] if r['status']=='accepted'}
        codes=[c for c in codes if c not in accepted]
    if args.limit:codes=codes[:args.limit]
    records=[];errors=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs={pool.submit(one,code,args.expected_nav_date):code for code in codes}
        for n,job in enumerate(as_completed(jobs),1):
            try:records.append(job.result())
            except Exception as error:errors.append({'code':jobs[job],'error':str(error)[:200]})
            if n%100==0:print('SSE official NAV',n,'/',len(codes),'errors',len(errors),flush=True)
    path=OUT/f'{args.expected_nav_date}.json'
    # The current PCF advances daily. A later retry must not erase previously
    # archived exact-valuation-date evidence merely because today's PCF is newer.
    if path.exists():
        previous=json.loads(path.read_text(encoding='utf8'))
        accepted={r['code']:r for r in previous.get('records',[]) if r.get('status')=='accepted'}
        for record in records:
            if record.get('status')=='accepted':
                old=accepted.get(record['code'])
                if old and old['nav']!=record['nav']:
                    errors.append({'code':record['code'],'error':'official NAV revision detected','old':old['nav'],'new':record['nav']})
                    continue
                accepted[record['code']]=record
        records=list(accepted.values())+[r for r in records if r.get('status')!='accepted' and r['code'] not in accepted]
    out={'as_of':args.expected_nav_date,'source_sql_id':SQL_ID,'records':records,'errors':errors,
         'note':'NAV from PCF is accepted only when PRE_TRADING_DAY equals target valuation date. Current SSE endpoint is not a historical archive.'}
    path.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({'requested':len(codes),'accepted':sum(r['status']=='accepted' for r in records),
                      'stale':sum(r['status']=='stale_pcf' for r in records),
                      'errors':len(errors)},ensure_ascii=False))


if __name__=='__main__':main()
