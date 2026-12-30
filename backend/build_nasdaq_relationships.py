"""Join issuer-named Nasdaq-100 disclosures to the official NDX factsheet."""
import hashlib,json,re
from datetime import datetime,timezone
from pathlib import Path
from build_hsi_relationships import compact
ROOT=Path(__file__).resolve().parent
SOURCE='https://indexes.nasdaq.com/docs/FS_NDX.pdf'

def main():
    directory=ROOT/'mapping-evidence/global-indices'
    pdf=directory/'NDX.pdf';catalogue=(directory/'NDX.txt').read_text(encoding='utf8')
    if 'NASDAQ-100' not in catalogue.upper() or 'NDX' not in catalogue:raise ValueError('NDX source identity not confirmed')
    read=lambda path:json.loads(path.read_text(encoding='utf8'))
    records=[];unresolved=[]
    for fund in read(ROOT/'etf-index-sector-ledger.json')['records']:
        if fund['verification_status']!='pending' and fund['mapping_status']!='issuer_named_nasdaq_official_factsheet':continue
        name=compact(fund.get('index_name'))
        if name!='纳斯达克100指数':continue
        code=fund['etf_code'];docs={}
        for folder in ('unmapped-legal-lists','mapping-lists','mapping-all-lists','unmapped-all-lists'):
            path=ROOT/'announcement-evidence'/folder/f'{code}.json'
            if path.exists():
                for row in read(path).get('records',[]):
                    if any(k in row.get('TITLE','') for k in ('招募说明书','产品资料概要','季度报告','中期报告','年度报告')):docs[row['ID']]=row
        proof=None
        for doc in sorted(docs.values(),key=lambda r:r.get('PUBLISHDATE',''),reverse=True):
            path=ROOT/'announcement-evidence/documents'/(doc['ID']+'.txt')
            if not path.exists():continue
            text=compact(path.read_text(encoding='utf8'));title=compact(doc.get('TITLE',''))
            title_proof=doc.get('FUNDCODE')==code and len(title)>=20 and title[:20] in text[:2000]
            if (code in text or title_proof) and re.search(r'(?:标的指数|跟踪标的|业绩比较基准).{0,100}'+re.escape(name),text):
                proof={'document_id':doc['ID'],'document_date':doc.get('PUBLISHDATE','')[:10],
                       'document_url':f'https://pdf.dfcfw.com/pdf/H2_{doc["ID"]}_1.pdf',
                       'fund_code_basis':'document_body_code' if code in text else 'exact_listing_metadata_and_matching_cover_title',
                       'sha256':hashlib.sha256(path.read_bytes()).hexdigest()};break
        if not proof:unresolved.append({'etf_code':code,'reason':'issuer_exact_tracking_context_not_yet_confirmed'});continue
        records.append({'etf_code':code,'index_code':'NDX','index_name':fund['index_name'],'provider':'NASDAQ',
            'relation_type':'tracking','mapping_status':'issuer_named_nasdaq_official_factsheet',
            'source':proof['document_url'],'provider_source':SOURCE,'issuer_evidence':proof,
            'asset_bucket':'crossborder_equity','market_direction':'美国·纳斯达克100',
            'catalogue_sha256':hashlib.sha256(pdf.read_bytes()).hexdigest(),
            'historical_validity':'requires_point_in_time_review'})
    out={'records':records,'unresolved':unresolved,'source':SOURCE,'observed_at':datetime.now(timezone.utc).isoformat(),
         'note':'Provider NDX identity and issuer tracking-name proof; currency, return variant and historical validity still need separate price-series matching.'}
    (ROOT/'official-nasdaq-relationships.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    print({'verified':len(records),'requires_issuer_proof':len(unresolved)})

if __name__=='__main__':main()
