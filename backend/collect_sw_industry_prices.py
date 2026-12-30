"""Archive official SW31 closes; never substitute ETF returns for sector returns."""
import argparse,hashlib,json
from concurrent.futures import ThreadPoolExecutor,as_completed
from datetime import datetime,timezone
from decimal import Decimal
from pathlib import Path
import requests
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'industry-prices';OUT.mkdir(exist_ok=True)
def one(path,start,end):
    seed=json.loads(path.read_text(encoding='utf8'));code=path.stem[3:]
    url='https://www.swsresearch.com/institute-sw/api/index_publish/trend/'
    response=requests.get(url,params={'swindexcode':code,'period':'DAY'},headers={'User-Agent':'Mozilla/5.0'},
                          verify=str(ROOT/'industry-exposure/pit-seed/sws-ca-bundle.pem') if (ROOT/'industry-exposure/pit-seed/sws-ca-bundle.pem').exists() else True,timeout=30)
    response.raise_for_status();raw=response.content
    (OUT/(code+'-raw.json')).write_bytes(raw)
    rows=response.json()['data'];prices={}
    for r in rows:
        day=r['bargaindate'][:10]
        if r['swindexcode']!=code:raise ValueError('SW index identity mismatch')
        if not start<=day<=end:continue
        value=str(r['closeindex'])
        if not Decimal(value).is_finite() or Decimal(value)<=0:raise ValueError('Invalid close')
        if day in prices and prices[day]!=value:raise ValueError('Conflicting daily closes')
        prices[day]=value
    return {'code':code,'sector':seed['sector'],'prices':prices,'source':response.url,
            'retrieved_at':datetime.now(timezone.utc).isoformat(),'response_sha256':hashlib.sha256(raw).hexdigest(),
            'currency':'CNY','return_kind':'price_index','no_date_fill':True}
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--end-date');args=parser.parse_args()
    radar=json.loads((ROOT/'rolling-radar-5d.json').read_text(encoding='utf8'))['snapshots'];start,end=radar[0]['dates'][0],radar[-1]['as_of']
    if args.end_date:end=args.end_date
    records=[];errors=[]
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs={pool.submit(one,p,start,end):p.stem for p in (ROOT/'industry-exposure').glob('sw-*.json')}
        for job in as_completed(jobs):
            try:records.append(job.result())
            except Exception as e:errors.append({'code':jobs[job],'error':str(e)})
    output={'records':records,'errors':errors,'range':[start,end],'source_method_reference':'AKShare index_hist_sw endpoint; TLS verified using archived CA chain'}
    (ROOT/'sw-industry-price-history.json').write_text(json.dumps(output,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    print({'industries':len(records),'price_rows':sum(len(r['prices']) for r in records),'errors':len(errors)})
if __name__=='__main__':main()
