"""Verify named issuer disclosure against the official HSI catalogue; no fuzzy joins."""
import hashlib,json,re,unicodedata
from collections import defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parent
URL='https://www.hsi.com.hk/content/dam/wpb/hsil/index/index_catalogue_sc.pdf'

def compact(s):return re.sub(r'\s+','',unicodedata.normalize('NFKC',s or ''))

def main():
    directory=ROOT/'mapping-evidence/hsi';pdf=directory/'index_catalogue_sc.pdf'
    text=(directory/'index_catalogue_sc.txt').read_text(encoding='utf8')
    catalogue=defaultdict(set)
    for line in text.splitlines():
        m=re.search(r'([\u4e00-\u9fff][\u4e00-\u9fffA-Za-z0-9（）()& /+%－-]*?)\s{2,}\.([A-Z0-9]+)\s+',line)
        if m:catalogue[compact(m[1])].add(m[2])
    read=lambda path:json.loads(path.read_text(encoding='utf8'))
    ledger=read(ROOT/'etf-index-sector-ledger.json');records=[];unresolved=[]
    for fund in ledger['records']:
        if fund['verification_status']!='pending' and fund['mapping_status']!='issuer_exact_name_official_hsi_catalogue':continue
        name=compact(fund['index_name']);tickers=catalogue.get(name,set())
        if len(tickers)!=1:continue
        code=fund['etf_code'];docs={}
        for folder in ('pending-legal-lists','unmapped-legal-lists','mapping-lists','mapping-all-lists','unmapped-all-lists'):
            path=ROOT/'announcement-evidence'/folder/f'{code}.json'
            if path.exists():
                for row in read(path).get('records',[]):
                    if any(k in row.get('TITLE','') for k in ('招募说明书','产品资料概要','季度报告','中期报告','年度报告')):docs[row['ID']]=row
        proof=None
        for doc in sorted(docs.values(),key=lambda r:r.get('PUBLISHDATE',''),reverse=True):
            path=ROOT/'announcement-evidence/documents'/(doc['ID']+'.txt')
            if not path.exists():continue
            content=compact(path.read_text(encoding='utf8'))
            title=compact(doc.get('TITLE',''))
            title_proof=doc.get('FUNDCODE')==code and len(title)>=20 and title[:20] in content[:2000]
            # Some prospectuses omit the security code. In that case require both
            # exact fund-code metadata and a matching document title on its cover.
            if name in content and (code in content or title_proof) and re.search(r'(?:标的指数|跟踪标的|业绩比较基准).{0,100}'+re.escape(name),content):
                proof={'document_id':doc['ID'],'document_date':doc.get('PUBLISHDATE','')[:10],
                       'fund_code_basis':'document_body_code' if code in content else 'exact_listing_metadata_and_matching_cover_title',
                       'document_url':f'https://pdf.dfcfw.com/pdf/H2_{doc["ID"]}_1.pdf',
                       'sha256':hashlib.sha256(path.read_bytes()).hexdigest()};break
        if not proof:
            unresolved.append({'etf_code':code,'index_name':fund['index_name'],'reason':'issuer_exact_tracking_context_not_yet_confirmed'});continue
        enhanced='增强' in fund['name']
        records.append({'etf_code':code,'index_code':next(iter(tickers)),'index_name':fund['index_name'],'provider':'HSI',
                        'relation_type':'enhanced_benchmark' if enhanced else 'tracking',
                        'verification_status':'verified','mapping_status':'issuer_exact_name_official_hsi_catalogue',
                        'source':proof['document_url'],'provider_source':URL,'issuer_evidence':proof,
                        'catalogue_sha256':hashlib.sha256(pdf.read_bytes()).hexdigest(),
                        'historical_validity':'requires_point_in_time_review',
                        'asset_bucket':'crossborder_equity' if '海外' in (fund['fund_type'] or '') else 'domestic_equity'})
    result={'records':records,'unresolved':unresolved,'catalogue_names':len(catalogue),
            'note':'Refinitiv ticker kept in HSI provider namespace; no implied CSI/CNI code equivalence. Current proof only, no full-year backfill.'}
    (ROOT/'official-hsi-relationships.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print({'verified':len(records),'requires_issuer_proof':len(unresolved),'catalogue_names':len(catalogue)})

if __name__=='__main__':main()
