"""Issuer-declared tracking target corroborated against the CSI registry."""
import hashlib,json,re
from pathlib import Path
from build_hsi_relationships import compact
ROOT=Path(__file__).resolve().parent

def main():
    registry_path=ROOT/'exchange/csi-full-list.json'
    registry={r['indexCode']:r for r in json.loads(registry_path.read_text(encoding='utf8'))['data']}
    selected=json.loads((ROOT/'remaining-mapping-evidence.json').read_text(encoding='utf8'))['selected']
    known_ids={r['document']['ID'] for r in selected}
    for code in ('512970','530080'):
        path=ROOT/'announcement-evidence/pending-legal-lists'/(code+'.json')
        if path.exists():
            for doc in json.loads(path.read_text(encoding='utf8'))['records']:
                if doc['ID'] not in known_ids and (ROOT/'announcement-evidence/documents'/(doc['ID']+'.txt')).exists():
                    selected.append({'etf_code':code,'document':doc});known_ids.add(doc['ID'])
    ledger=json.loads((ROOT/'etf-index-sector-ledger.json').read_text(encoding='utf8'))['records']
    records=[];conflicts=[]
    for fund in ledger:
        if fund['verification_status']!='pending' and fund['mapping_status']!='issuer_target_corresponds_to_csi_registry':continue
        if fund['etf_code'] not in ('512970','530080'):continue
        name=compact(fund['index_name']);proofs=[]
        for entry in selected:
            if entry['etf_code']!=fund['etf_code']:continue
            doc=entry['document'];path=ROOT/'announcement-evidence/documents'/(doc['ID']+'.txt')
            text=compact(path.read_text(encoding='utf8'));title=compact(doc['TITLE'])
            if fund['etf_code'] not in text and not (doc.get('FUNDCODE')==fund['etf_code'] and title[:20] in text[:2000]):continue
            if not re.search(r'(?:标的指数|跟踪标的|业绩比较基准).{0,100}'+re.escape(name),text):continue
            codes=set(re.findall(r'指数代码[:：]?([A-Z]?\d{5,6})(?!\d)',text)).intersection(registry)
            # For a named registry index, accept only an exact unique full-name
            # correspondence; no abbreviation or fuzzy-name inference.
            direct={c for c,r in registry.items() if compact(r['indexName']+'指数')==name}
            candidates=codes if codes else direct
            if len(candidates)!=1:continue
            index=next(iter(candidates));r=registry[index]
            proofs.append({'etf_code':fund['etf_code'],'index_code':index,'index_name':fund['index_name'],'provider':'CSI',
                'relation_type':'tracking','mapping_status':'issuer_target_corresponds_to_csi_registry',
                'source':f'https://pdf.dfcfw.com/pdf/H2_{doc["ID"]}_1.pdf','provider_source':'https://www.csindex.com.cn/',
                'asset_bucket':'domestic_equity','issuer_document_id':doc['ID'],'issuer_document_date':doc['PUBLISHDATE'][:10],
                'issuer_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
                'registry_local_file':'exchange/csi-full-list.json','registry_sha256':hashlib.sha256(registry_path.read_bytes()).hexdigest(),
                'evidence_tier':'issuer_explicit_index_code' if codes else 'issuer_exact_target_name_unique_registry_name',
                'provider_tracked_flag':r.get('ifTrackedEn'),
                'caution':'Provider tracked-product flag/list may disagree with issuer; preserve discrepancy, do not infer delisting.',
                'historical_validity':'requires_point_in_time_review'})
        if len({r['index_code'] for r in proofs})>1:conflicts.append({'etf_code':fund['etf_code'],'proofs':proofs})
        elif proofs:records.append(proofs[0])
    (ROOT/'csi-issuer-extensions.json').write_text(json.dumps({'records':records,'conflicts':conflicts},ensure_ascii=False,indent=2),encoding='utf8')
    print({'accepted':len(records),'conflicts':len(conflicts)})

if __name__=='__main__':main()
