"""以披露的跟踪标的归并，禁止用ETF简称推定指数。"""
import re,json,html
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from datetime import datetime,timezone
from exchange_probe import read
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'profiles';OUT.mkdir(exist_ok=True)
def one(item):
    code=item['code'];path=OUT/(code+'.json')
    if path.exists():return json.loads(path.read_text(encoding='utf8'))
    url=f'https://fundf10.eastmoney.com/jbgk_{code}.html'
    raw=read(url,'https://fund.eastmoney.com/')
    def field(name):
        m=re.search(r'<th[^>]*>'+name+r'</th>\s*<td[^>]*>(.*?)</td>',raw,re.S)
        return html.unescape(re.sub('<[^>]+>','',m.group(1))).strip() if m else None
    result={**item,'tracking_name':field('跟踪标的'),'fund_type':field('基金类型'),'source':url,'observed_at':datetime.now(timezone.utc).isoformat(),'effective_from':None,'effective_to':None,'historical_mapping_status':'unverified'}
    (OUT/(code+'.html')).write_text(raw,encoding='utf8')
    path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    return result
def main():
    path=ROOT/'universe.json'
    if path.exists():items=json.loads(path.read_text(encoding='utf8'))['universe']
    else:items=[{'code':r['SEC_CODE'],'name':r['SEC_NAME'],'exchange':'SSE'} for r in json.loads((ROOT/'exchange/sse-2026-12-18.json').read_text(encoding='utf8'))['result']]
    results=[];errors=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs={pool.submit(one,item):item['code'] for item in items}
        for n,f in enumerate(as_completed(jobs),1):
            try:results.append(f.result())
            except Exception as e:errors.append({'code':jobs[f],'error':str(e)})
            if n%100==0:print('profiles',n,'/',len(items),flush=True)
    (ROOT/'mapping-candidates.json').write_text(json.dumps({'records':results,'errors':errors},ensure_ascii=False,indent=2),encoding='utf8')
    print('done',len(results),'errors',len(errors),flush=True)
if __name__=='__main__':main()
