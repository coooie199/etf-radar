"""交易所全量清单与一年沪市份额原始归档。缓存可断点续跑。"""
import json,re,time,hashlib,shutil
from datetime import date,timedelta,datetime,timezone
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from urllib.parse import urlencode
from exchange_probe import read

ROOT=Path(__file__).resolve().parent
CACHE=ROOT/'industry-raw';CACHE.mkdir(exist_ok=True)
def validate_cache(key,data):
    if not isinstance(data,dict) and not key.startswith('szse-list-'):return False
    if key.startswith('nav-'):
        inner=data.get('Data')
        return isinstance(inner,dict) and isinstance(inner.get('LSJZList'),list) and bool(inner['LSJZList'])
    if key.startswith('sse-'):return isinstance(data.get('result'),list)
    if key.startswith(('index-','products-')):return isinstance(data.get('data'),list) and bool(data['data'])
    if key.startswith('szse-list-'):return isinstance(data,list) and bool(data) and isinstance(data[0].get('data'),list)
    return False
def cached(key,url,referer):
    path=CACHE/(key+'.json')
    if path.exists():
        try:
            old=json.loads(path.read_text(encoding='utf8'))
            if validate_cache(key,old):return old
        except (ValueError,TypeError):pass
        evidence=ROOT/'invalid-cache';evidence.mkdir(exist_ok=True)
        target=evidence/path.name
        if not target.exists():shutil.copy2(path,target)
    error=None
    for attempt in range(3):
        try:
            raw=read(url,referer);data=json.loads(raw)
            if not validate_cache(key,data):raise ValueError('invalid structure or empty data')
            temp=path.with_suffix('.json.tmp');temp.write_text(raw,encoding='utf8');temp.replace(path)
            (CACHE/(key+'.meta.json')).write_text(json.dumps({'url':url,'retrieved_at':datetime.now(timezone.utc).isoformat(),'sha256':hashlib.sha256(raw.encode()).hexdigest()}),encoding='utf8')
            return data
        except Exception as e:error=e;time.sleep(attempt+1)
    raise error
def sse(day):
    params={'isPagination':'true','pageHelp.pageSize':'10000','pageHelp.pageNo':'1','sqlId':'COMMON_SSE_ZQPZ_ETFZL_XXPL_ETFGM_SEARCH_L','STAT_DATE':day}
    data=cached('sse-'+day,'https://query.sse.com.cn/commonQuery.do?'+urlencode(params),'https://www.sse.com.cn/')
    rows=data.get('result')
    if not isinstance(rows,list):raise ValueError('SSE result缺失')
    if any(r['STAT_DATE']!=day for r in rows):raise ValueError('SSE日期不一致')
    return rows
def szse(page):
    params={'SHOWTYPE':'JSON','CATALOGID':'1000_lf','TABKEY':'tab1','PAGENO':page,'selectJjlb':'ETF'}
    return cached('szse-list-'+str(page),'https://fund.szse.cn/api/report/ShowReport/data?'+urlencode(params),'https://fund.szse.cn/')[0]
def strip(x):return re.sub('<[^>]*>','',x).strip()
def main():
    end=date(2026,12,18);start=date(2025,12,11)
    days=[(start+timedelta(days=i)).isoformat() for i in range((end-start).days+1) if (start+timedelta(days=i)).weekday()<5]
    failures=[];records={}
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs={pool.submit(sse,d):d for d in days}
        for n,future in enumerate(as_completed(jobs),1):
            day=jobs[future]
            try:records[day]=future.result()
            except Exception as e:failures.append({'date':day,'error':str(e)})
            if n%30==0:print('SSE',n,'/',len(days),flush=True)
    first=szse(1);szrows=first['data']
    with ThreadPoolExecutor(max_workers=3) as pool:
        for result in pool.map(szse,range(2,first['metadata']['pagecount']+1)):szrows.extend(result['data'])
    latest=records[end.isoformat()]
    universe=[{'code':r['SEC_CODE'],'name':r['SEC_NAME'],'exchange':'SSE','exchange_type':r['ETF_TYPE'],'mapping_status':'pending'} for r in latest]
    for r in szrows:
        universe.append({'code':strip(r['sys_key']),'name':strip(r['jjjcurl']),'exchange':'SZSE','exchange_type':r['tzlb'],'listed':r['ssrq'],'mapping_status':'pending'})
    report={'as_of':end.isoformat(),'universe':universe,'sse_history_dates':sorted(d for d,r in records.items() if r),'sse_missing_requests':failures,'szse_history_status':'endpoint_returned_empty','szse_list_recordcount':first['metadata']['recordcount']}
    (ROOT/'universe.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({'universe':len(universe),'sse_dates':len(report['sse_history_dates']),'failures':len(failures),'szse':len(szrows)}),flush=True)
if __name__=='__main__':main()
