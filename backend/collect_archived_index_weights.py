"""Fetch public archive histories through the documented FTShare gateway.

No credentials, account registration or purchases. Store raw responses and
original spreadsheets; exact dates only. Monthly snapshots never fill days.
"""
import argparse,hashlib,json,time
from concurrent.futures import ThreadPoolExecutor,as_completed
from datetime import datetime,timezone
from decimal import Decimal as D
from pathlib import Path
import requests,pandas as pd
from threading import Event
ROOT=Path(__file__).resolve().parent
BASE='https://market.ft.tech/gateway/api/v1/market/data/index/'
HEADERS={'X-Client-Name':'ft-web'}
OUT=ROOT/'historical-weights/ftshare';OUT.mkdir(exist_ok=True,parents=True)
STOP=Event()
START,END='2025-12-11','2026-12-24'
REQUEST_PAUSE_SECONDS=3

def one(item):
    provider,code=item;path=OUT/(code+'.json')
    url=BASE+'index_weight_summary'
    if path.exists():raw=path.read_bytes();retrieved=datetime.fromtimestamp(path.stat().st_mtime,timezone.utc).isoformat()
    else:
        if STOP.is_set():raise ValueError('deferred_after_rate_limit')
        time.sleep(REQUEST_PAUSE_SECONDS)
        response=requests.get(url,params={'index_code':code,'page':1,'page_size':100},headers=HEADERS,timeout=25)
        if response.status_code==429:
            STOP.set()
            delay=int(response.headers.get('Retry-After','3600'))
            (OUT/'retry-not-before.txt').write_text(str(time.time()+delay),encoding='ascii')
            raise ValueError('rate_limited_429; remaining requests deferred; retry_after='+str(response.headers.get('Retry-After')))
        response.raise_for_status();raw=response.content;path.write_bytes(raw);retrieved=datetime.now(timezone.utc).isoformat()
    data=json.loads(raw)
    if data.get('code')!=200:raise ValueError('API not successful: '+str(data.get('message')))
    rows=data['data']['index_weights'];result=[]
    for index in rows:
        if index['index_code']!=code:raise ValueError('Requested index mismatch')
        for period in index['periods']:
            day=period['date'];components=period.get('components',[])
            if not START<=day<=END:continue
            if len({s['component_code'] for s in components})!=len(components):raise ValueError('Duplicate securities')
            total=sum((D(s['weight']) for s in components),D(0))
            if not components or any(D(s['weight'])<0 for s in components) or abs(total-100)>D('.5'):raise ValueError('Not a plausible complete weight snapshot')
            result.append({'provider':provider,'index_code':code,'economic_date':day,'components':components,
                'component_count':len(components),'reported_weight_sum_pct':str(total),'rounding_residual_pct':str(100-total),
                'source':url+'?index_code='+code+'&page=1&page_size=100','url_hash':period.get('url_hash'),
                'response_cached_at':retrieved,'response_sha256':hashlib.sha256(raw).hexdigest(),
                'published_at':None,'source_kind':'third_party_historical_archive',
                'upstream_official_identity_not_independently_proven':True,'not_daily_or_strict_pit':True})
    return result

def main():
    global START,END,REQUEST_PAUSE_SECONDS
    radar=json.loads((ROOT/'rolling-radar-5d.json').read_text(encoding='utf8'))['snapshots']
    START,END=radar[0]['dates'][0],radar[-1]['as_of']
    parser=argparse.ArgumentParser();parser.add_argument('--cached-only',action='store_true');parser.add_argument('--delay-seconds',type=float,default=3);args=parser.parse_args()
    REQUEST_PAUSE_SECONDS=max(3,args.delay_seconds)
    retry=OUT/'retry-not-before.txt'
    if args.cached_only or retry.exists() and float(retry.read_text())>time.time():STOP.set()
    exposure=json.loads((ROOT/'sw-industry-exposure.json').read_text(encoding='utf8'))['records']
    identities=sorted({(r['provider'],r['index_code']) for r in exposure})
    for code,name in [('000300','ft-gateway-summary.txt'),('000992','ft-summary-000992.json'),('399006','ft-summary-399006.json')]:
        source=ROOT/'historical-weights/source-probes'/name;target=OUT/(code+'.json')
        if source.exists() and not target.exists():target.write_bytes(source.read_bytes())
        identity=('CNI' if code=='399006' else 'CSI',code)
        if identity not in identities:identities.append(identity)
    # A provider-less endpoint cannot resolve code collisions safely.
    counts={code:sum(c==code for _,c in identities) for _,code in identities}
    targets=[r for r in identities if counts[r[1]]==1];records=[];errors=[]
    with ThreadPoolExecutor(max_workers=1) as pool:
        jobs={pool.submit(one,target):target for target in targets}
        for n,job in enumerate(as_completed(jobs),1):
            try:records.extend(job.result())
            except Exception as e:errors.append({'provider':jobs[job][0],'index_code':jobs[job][1],'error':str(e)})
            if n%50==0:print({'processed':n,'snapshots':len(records),'errors':len(errors)},flush=True)
    # Validate a few original downloadable spreadsheets independently of JSON.
    samples=[]
    sample_seed=ROOT/'historical-weights/source-probes/ft-download-sample.xls'
    sample_target=OUT/'000300-2026-12-14.xls'
    if sample_seed.exists() and not sample_target.exists():sample_target.write_bytes(sample_seed.read_bytes())
    sample_records=[r for r in records if (OUT/(r['index_code']+'-'+r['economic_date']+'.xls')).exists()]
    for r in sample_records:
        try:
            path=OUT/(r['index_code']+'-'+r['economic_date']+'.xls');url=BASE+'index_weight/'+r['url_hash']
            if not path.exists():
                response=requests.get(url,headers=HEADERS,timeout=25);response.raise_for_status();path.write_bytes(response.content)
            table=pd.read_excel(path,dtype=str)
            dates=table.iloc[:,0].astype(str).str.replace('-','',regex=False).str[:8].unique().tolist()
            if dates!=[r['economic_date'].replace('-','')]:raise ValueError('Spreadsheet economic date mismatch: '+str(dates))
            if len(table)!=r['component_count']:raise ValueError('Spreadsheet row count mismatch')
            # CSI files carry explicit index identity and a different layout
            # from CNI files. Compare the actual weights, not just row counts.
            if 'Index Code' in ' '.join(map(str,table.columns)):
                if set(table.iloc[:,1].str.zfill(6))!={r['index_code']}:raise ValueError('Spreadsheet index identity mismatch')
                code_column=4
            else:code_column=1
            spreadsheet={str(row.iloc[code_column]).zfill(6):D(str(row.iloc[-1])) for _,row in table.iterrows()}
            expected={c['component_code']:D(c['weight']) for c in r['components']}
            if spreadsheet!=expected:raise ValueError('Original spreadsheet weights differ from JSON archive')
            samples.append({'index_code':r['index_code'],'economic_date':r['economic_date'],'rows':len(table),
                'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'source':url,'file':str(path.relative_to(ROOT))})
        except Exception as e:samples.append({'index_code':r['index_code'],'economic_date':r['economic_date'],'error':str(e)})
    records.sort(key=lambda r:(r['provider'],r['index_code'],r['economic_date']))
    output={'records':records,'errors':errors,'sample_original_files':samples,'requested_indices':len(targets),
        'covered_indices':len({(r['provider'],r['index_code']) for r in records}),
        'source_code_reference':'https://github.com/xianyu22/FTdata/blob/main/scripts/index/get_index_weight.py',
        'method':'Actual archive dates only; no carry/interpolation/current backfill. Not verified daily original publisher PIT.',
        'credentials_used':False,'purchases_made':False,
        'retry_not_before_utc':datetime.fromtimestamp(float(retry.read_text()),timezone.utc).isoformat() if retry.exists() else None,
        'rate_limit_note':'HTTP429 retry-after respected; deferred indices are not evidence of missing source data.'}
    (ROOT/'archived-index-weights.json').write_text(json.dumps(output,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    print({'requested':len(targets),'covered':output['covered_indices'],'snapshots':len(records),'errors':len(errors),'samples':samples})
if __name__=='__main__':main()
