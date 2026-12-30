"""Confirm ETF identity against the index provider's product relationship endpoint."""
import json,time,re,unicodedata,hashlib
from datetime import datetime,timezone
import requests
from build_universe import ROOT
from code_identity import index_identity
def main():
    read=lambda name:json.loads((ROOT/name).read_text(encoding='utf8'))
    universe={r['code']:r for r in read('universe.json')['universe']}
    names={r['indexcode']:r.get('indexfullcname') or r.get('indexname') for r in read('cni-index-catalog.json')['rows']}
    targets={r['index_code'] for r in read('cni-reviewed-candidates.json')['records']}
    for row in read('cni-mapping-audit.json')['records']:
        targets.update(r['index_code'] for r in row.get('cni_candidates',[]))
    # Names only select endpoints to inspect; acceptance still requires exact ETF code
    # in the provider's product list, never a fuzzy-name inferred relationship.
    def normalized(value):
        value=unicodedata.normalize('NFKC',str(value or ''))
        return re.sub(r'\s+|\(价格\)|指数|价格','',value).upper()
    profile_names={normalized(json.loads(p.read_text(encoding='utf8')).get('tracking_name')) for p in (ROOT/'profiles').glob('*.json')}
    for row in read('cni-index-catalog.json')['rows']:
        if any(normalized(row.get(k)) in profile_names for k in ('indexname','indexfullcname')):
            targets.add(row['indexcode'])
    # Preserve each collection run instead of overwriting the evidence of prior runs.
    prior=ROOT/'official-cni-product-mappings.json'
    if prior.exists():
        archive=ROOT/'mapping-evidence/cni-runs';archive.mkdir(parents=True,exist_ok=True)
        (archive/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')+'.json')).write_bytes(prior.read_bytes())
    out=ROOT/'mapping-evidence/cni-products';out.mkdir(parents=True,exist_ok=True)
    records=[];errors=[]
    for n,code in enumerate(sorted(targets),1):
        url=f'https://www.cnindex.com.cn/info/fund?indexCode={code}&pageNum=1&rows=2000'
        try:
            response=requests.get(url,timeout=25);response.raise_for_status();payload=response.json();data=payload.get('data') or {}
            rows=data.get('rows') or []
            if payload.get('code')!=200 or len(rows)!=int(data.get('total',0)):raise ValueError('Invalid or incomplete product list')
            observed=datetime.now(timezone.utc).isoformat()
            evidence=json.dumps({'url':url,'observed_at':observed,'response':payload},ensure_ascii=False,indent=2)
            versions=out/'versions';versions.mkdir(exist_ok=True)
            digest=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
            version=versions/f'{code}-{digest}.json'
            if not version.exists():version.write_text(evidence,encoding='utf8')
            (out/f'{code}.json').write_text(evidence,encoding='utf8')
            for p in rows:
                etf=str(p.get('fundCode') or '').strip().split('.')[0]
                if etf not in universe or p.get('fundType')!='ETF':continue
                if index_identity(p.get('fundIndexCode'))['code']!=code:raise ValueError('Index identity mismatch')
                records.append({'etf_code':etf,'index_code':code,'tracking_name':names.get(code,code),
                                'source':url,'evidence_tier':'official_provider_product_list','observed_at':observed,
                                'listed':universe[etf].get('listed') or str(p.get('fundDate') or '')[:10]})
            time.sleep(.3)
        except Exception as e:errors.append({'index_code':code,'error':str(e)[:200]})
        if n%20==0:print('CNI product relationships',n,'/',len(targets),'matches',len(records),'errors',len(errors),flush=True)
    by_code={}
    for row in records:by_code.setdefault(row['etf_code'],[]).append(row)
    conflicts={code:rows for code,rows in by_code.items() if len({r['index_code'] for r in rows})>1}
    accepted=[rows[0] for code,rows in by_code.items() if code not in conflicts]
    result={'records':accepted,'conflicts':conflicts,'errors':errors,'requested_indices':len(targets)}
    (ROOT/'official-cni-product-mappings.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print({'accepted':len(accepted),'conflicts':len(conflicts),'errors':len(errors)})
if __name__=='__main__':main()
