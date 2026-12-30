"""Collect one day of official SSE and SZSE ETF shares without silent overwrite."""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from io import BytesIO
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pandas as pd

from build_universe import ROOT
from exchange_probe import read


def main():
    p=argparse.ArgumentParser();p.add_argument('--date',required=True);args=p.parse_args()
    day=args.date
    sse_url='https://query.sse.com.cn/commonQuery.do?'+urlencode({
        'isPagination':'true','pageHelp.pageSize':'10000','pageHelp.pageNo':'1',
        'sqlId':'COMMON_SSE_ZQPZ_ETFZL_XXPL_ETFGM_SEARCH_L','STAT_DATE':day})
    sse_raw=read(sse_url,'https://www.sse.com.cn/')
    sse=json.loads(sse_raw).get('result',[])
    if not sse or any(r.get('STAT_DATE')!=day for r in sse):
        raise ValueError('SSE ETF shares missing or date mismatch')
    sz_url='https://www.szse.cn/api/report/ShowReport?'+urlencode({
        'SHOWTYPE':'xlsx','CATALOGID':'scsj_fund_jjgm','TABKEY':'tab1',
        'txtStart':day,'txtEnd':day,'jjlb':'ETF'})
    with urlopen(Request(sz_url,headers={'User-Agent':'Mozilla/5.0','Referer':'https://www.szse.cn/'}),timeout=60) as response:
        raw=response.read()
    frame=pd.read_excel(BytesIO(raw),dtype=str)
    required={'日期','基金代码','基金规模(份)'}
    if not required.issubset(frame.columns):raise ValueError('SZSE share columns changed')
    if len(frame)==0 or any(d!=day for d in frame['日期']):raise ValueError('SZSE ETF shares missing or date mismatch')
    # Publish neither exchange day until both responses pass exact-date checks.
    sse_path=ROOT/'industry-raw'/f'sse-{day}.json'
    if sse_path.exists() and sse_path.read_text(encoding='utf8')!=sse_raw:
        revision=ROOT/'audit-evidence'/f'sse-{day}-{datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")}-prior.json'
        revision.write_text(sse_path.read_text(encoding='utf8'),encoding='utf8')
    sse_path.write_text(sse_raw,encoding='utf8')
    (ROOT/'industry-raw'/f'sse-{day}.meta.json').write_text(json.dumps({
        'url':sse_url,'retrieved_at_utc':datetime.now(timezone.utc).isoformat(),
        'sha256':hashlib.sha256(sse_raw.encode('utf8')).hexdigest(),'rows':len(sse)},ensure_ascii=False,indent=2),encoding='utf8')
    sz_path=ROOT/'industry-raw'/f'szse-{day}.xlsx'
    sz_path.write_bytes(raw)
    (ROOT/'industry-raw'/f'szse-{day}.meta.json').write_text(json.dumps({
        'url':sz_url,'retrieved_at_utc':datetime.now(timezone.utc).isoformat(),
        'sha256':hashlib.sha256(raw).hexdigest(),'rows':len(frame)},ensure_ascii=False,indent=2),encoding='utf8')
    archive=ROOT/'szse-shares.json'
    old=json.loads(archive.read_text(encoding='utf8'))
    replacement=[{'date':r['日期'],'code':r['基金代码'].strip(),'shares':r['基金规模(份)'],'source':sz_url}
                 for r in frame.to_dict('records')]
    if len({r['code'] for r in replacement})!=len(replacement):raise ValueError('duplicate SZSE codes')
    previous={(r['date'],r['code']):r for r in old if r['date']==day}
    revised=[{'code':r['code'],'old':previous[(day,r['code'])]['shares'],'new':r['shares']}
             for r in replacement if (day,r['code']) in previous and previous[(day,r['code'])]['shares']!=r['shares']]
    if revised:
        (ROOT/'audit-evidence'/f'szse-{day}-revisions.json').write_text(json.dumps(revised,ensure_ascii=False,indent=2),encoding='utf8')
    merged=[r for r in old if r['date']!=day]+replacement
    archive.write_text(json.dumps(merged,ensure_ascii=False),encoding='utf8')
    print(json.dumps({'date':day,'sse_rows':len(sse),'szse_rows':len(replacement),'szse_revisions':len(revised)},ensure_ascii=False))


if __name__=='__main__':main()
