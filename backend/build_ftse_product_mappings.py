"""Exact ETF identifiers in LSEG's official APAC linked-product directory."""
import hashlib,json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parent
SOURCE='https://www.lseg.com/content/dam/ftse-russell/en_us/documents/other/ftse-russell-linked-etps-apac.pdf'

def main():
    directory=ROOT/'mapping-evidence/global-indices'
    text=(directory/'XIN9.txt').read_text(encoding='utf8');pdf=directory/'XIN9.pdf'
    records=[];conflicts=[]
    ledger=json.loads((ROOT/'etf-index-sector-ledger.json').read_text(encoding='utf8'))['records']
    for fund in ledger:
        if fund['verification_status']!='pending' and fund['mapping_status']!='official_ftse_linked_product_directory':continue
        code=fund['etf_code'];matches=[]
        for line in text.splitlines():
            m=re.search(r'\b'+code+r'\b\s+(.*?)\s+\d{1,2}/\d{1,2}/\d{4}\s+([A-Z][A-Z0-9]+)\s*$',line)
            if m:matches.append((m[1].strip(),m[2],line.strip()))
        if not matches:continue
        if len({m[1] for m in matches})!=1:conflicts.append({'etf_code':code,'matches':matches});continue
        name,index,evidence=matches[0]
        records.append({'etf_code':code,'index_code':index,'index_name':fund['index_name'],'provider_index_name':name,
            'provider':'FTSE','mapping_status':'official_ftse_linked_product_directory','relation_type':'tracking',
            'source':SOURCE,'provider_source':SOURCE,'evidence_line':evidence,
            'asset_bucket':'crossborder_equity' if '海外' in (fund.get('fund_type') or '') else 'domestic_equity',
            'source_sha256':hashlib.sha256(pdf.read_bytes()).hexdigest(),
            'historical_validity':'requires_point_in_time_review','price_series_matching':'currency_and_return_variant_separate_review'})
    (ROOT/'official-ftse-product-mappings.json').write_text(json.dumps({'records':records,'conflicts':conflicts},ensure_ascii=False,indent=2),encoding='utf8')
    print({'accepted':len(records),'conflicts':len(conflicts)})

if __name__=='__main__':main()
