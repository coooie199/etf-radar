"""Refresh official current weights, retain exact dates and use archived fallback."""
import argparse,hashlib,json,time,warnings
from concurrent.futures import ThreadPoolExecutor,as_completed
from datetime import datetime,timezone
from decimal import Decimal as D
from io import BytesIO
from pathlib import Path
from threading import Event
import pandas as pd,requests
ROOT=Path(__file__).resolve().parent
STOP=Event()
def main():
    p=argparse.ArgumentParser();p.add_argument('--missing-only',action='store_true');args=p.parse_args()
    warnings.filterwarnings('ignore',message='Workbook contains no default style.*')
    read=lambda n:json.loads((ROOT/n).read_text(encoding='utf8'))
    day=read('rolling-radar-5d.json')['snapshots'][-1]['as_of'];ledger=read('etf-index-sector-ledger.json')['records']
    regions={r['code']:r.get('index_metadata',{}).get('regionEn') for r in read('official-mappings.json')['records']}
    targets={(r['index_identity']['provider'],r['index_code']) for r in ledger if r['verification_status']=='verified' and r['relation_type']!='enhanced_benchmark' and r['asset_bucket']=='domestic_equity' and regions.get(r['etf_code']) in (None,'China Mainland') and (r.get('index_identity') or {}).get('provider') in ('CSI','CNI') and not any(w in (r.get('index_name') or '') for w in ('港股','香港','恒生','日本'))}
    # Retain established, explicitly domestic exposure indices as retrieval targets.
    targets.update((r['provider'],r['index_code']) for r in read('sw-industry-exposure.json')['records'])
    folder=ROOT/'latest-weight-evidence'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ');folder.mkdir(parents=True)
    candidates=[];errors=[];future=[]
    prior=read('latest-index-weights.json')['records'] if (ROOT/'latest-index-weights.json').exists() else []
    candidates.extend(r for r in prior if (r['provider'],r['index_code']) in targets)
    for path in (ROOT/'industry-exposure').glob('*.json'):
        if not path.stem.startswith(('csi-','cni-')):continue
        provider,code=path.stem.split('-',1);provider=provider.upper()
        if (provider,code) not in targets:continue
        try:
            payload=json.loads(path.read_text(encoding='utf8'));rows=payload['rows']
            normalized=[{'date':str(r['日期'])[:10],'code':str(r.get('成分券代码',r.get('样本代码'))).split('.')[0].zfill(6),'name':r.get('成分券名称',r.get('样本简称')),'weight':str(r['权重'])} for r in rows]
            dates={r['date'] for r in normalized}
            if len(dates)==1:candidates.append({'provider':provider,'index_code':code,'economic_date':next(iter(dates)),'components':[{'component_code':r['code'],'component_name':r['name'],'weight':r['weight']} for r in normalized],'source':payload['source'],'source_kind':'official_cached_weight_file','evidence_file':str(path.relative_to(ROOT))})
        except Exception as error:errors.append({'provider':provider,'index_code':code,'stage':'cached','error':str(error)})
    for row in read('archived-index-weights.json')['records']:
        if (row['provider'],row['index_code']) in targets:candidates.append({**row,'source_kind':'third_party_historical_archive'})
    def fetch(key):
        provider,code=key
        if provider=='CSI' and STOP.is_set():raise ValueError('deferred_after_official_access_rejection')
        url=f'https://oss-ch.csindex.com.cn/static/html/csindex/public/uploads/file/autofile/closeweight/{code}closeweight.xls' if provider=='CSI' else 'https://www.cnindex.com.cn/sample-detail/download-history?indexcode='+code
        response=requests.get(url,headers={'User-Agent':'Mozilla/5.0','Referer':'https://www.csindex.com.cn/' if provider=='CSI' else 'https://www.cnindex.com.cn/'},timeout=20)
        if provider=='CSI' and response.status_code in (403,429):STOP.set()
        response.raise_for_status();raw=response.content
        file=folder/(provider+'-'+code+'.xls');file.write_bytes(raw)
        frame=pd.read_excel(BytesIO(raw),dtype=str);columns=list(frame.columns)
        def field(prefix):return next(c for c in columns if str(c).strip().startswith(prefix))
        dc=field('日期');cc=field('成分券代码' if provider=='CSI' else '样本代码');nc=field('成分券名称' if provider=='CSI' else '样本简称');wc=field('权重')
        dates={str(v)[:10] for v in frame[dc]}
        if len(dates)!=1:raise ValueError('Mixed economic dates in weight file')
        parts=[{'component_code':str(r[cc]).split('.')[0].zfill(6),'component_name':r[nc],'weight':str(r[wc]).replace('%','')} for r in frame.to_dict('records')]
        return {'provider':provider,'index_code':code,'economic_date':next(iter(dates)),'components':parts,'source':url,
            'source_kind':'official_current_weight_file','evidence_file':str(file.relative_to(ROOT)),'sha256':hashlib.sha256(raw).hexdigest(),'retrieved_at_utc':datetime.now(timezone.utc).isoformat()}
    with ThreadPoolExecutor(max_workers=3) as pool:
        prior_keys={(r['provider'],r['index_code']) for r in prior} if args.missing_only else set()
        jobs={pool.submit(fetch,key):key for key in sorted(targets-prior_keys)}
        for n,job in enumerate(as_completed(jobs),1):
            try:candidates.append(job.result())
            except Exception as error:errors.append({'provider':jobs[job][0],'index_code':jobs[job][1],'stage':'refresh','error':str(error)[:220]})
            if n%50==0:print({'weights_checked':n,'targets':len(targets),'request_issues':len(errors)},flush=True)
    selected={};invalid=[]
    for row in candidates:
        key=(row['provider'],row['index_code']);economic=row['economic_date']
        try:
            datetime.strptime(economic,'%Y-%m-%d')
            if economic>day:future.append({'provider':key[0],'index_code':key[1],'economic_date':economic});continue
            parts=row['components'];total=sum((D(p['weight']) for p in parts),D(0))
            if not parts or len({(p['component_code'],p['component_name']) for p in parts})!=len(parts) or any(not D(p['weight']).is_finite() or D(p['weight'])<0 for p in parts) or abs(total-100)>D('.5'):raise ValueError('Invalid complete-weight candidate')
            row={**row,'reported_weight_sum_pct':str(total)}
            rank=(economic,row['source_kind'].startswith('official'))
            old=selected.get(key)
            if old is None or rank>(old['economic_date'],old['source_kind'].startswith('official')):selected[key]=row
        except Exception as error:invalid.append({'provider':key[0],'index_code':key[1],'error':str(error)})
    out={'as_of':day,'records':list(selected.values()),'requested_indices':len(targets),'missing':[{'provider':p,'index_code':c} for p,c in sorted(targets-set(selected))],
        'refresh_issues':errors,'invalid_candidates':invalid,'future_dated_candidates_excluded':future,'selection_rule':'latest economic date no later than observation; official preferred on same date; third-party fallback explicitly marked',
        'retrieved_at_utc':datetime.now(timezone.utc).isoformat(),'original_publication_times_not_fully_verified':True}
    (ROOT/'latest-index-weights.json').write_text(json.dumps(out,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    print({'selected_indices':len(selected),'requested_indices':len(targets),'refresh_issues':len(errors),'future_candidates_excluded':len(future)})
if __name__=='__main__':main()
