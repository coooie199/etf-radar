"""Refresh unresolved ETF issuer evidence with bounded public-document requests."""
import json
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from collect_mapping_announcements import one as listing
from collect_split_documents import one as download
ROOT=Path(__file__).resolve().parent

def main():
    ledger=json.loads((ROOT/'etf-index-sector-ledger.json').read_text(encoding='utf8'))
    codes=[r['etf_code'] for r in ledger['records'] if r['verification_status']=='pending']
    directory=ROOT/'announcement-evidence/pending-legal-lists';directory.mkdir(exist_ok=True)
    chosen=[];errors=[]
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs={pool.submit(listing,c,1,directory):c for c in codes}
        for future in as_completed(jobs):
            code=jobs[future]
            try:
                rows=future.result()['records'];docs=sorted((r for r in rows if any(k in r['TITLE'] for k in ('产品资料概要','招募说明书'))),key=lambda r:r['PUBLISHDATE'],reverse=True)
                summaries=[r for r in docs if '产品资料概要' in r['TITLE']]
                if docs:chosen.append({'etf_code':code,'document':summaries[0] if summaries else docs[0]})
                else:errors.append({'etf_code':code,'error':'no_legal_document_in_disclosed_list'})
                if code in ('512970','530080','159740','562220'):
                    prospectus=next((r for r in docs if '招募说明书' in r['TITLE']),None)
                    if prospectus:chosen.append({'etf_code':code,'document':prospectus})
            except Exception as error:errors.append({'etf_code':code,'error':str(error)})
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs={pool.submit(download,r['document']):r for r in chosen}
        for future in as_completed(jobs):
            try:future.result()
            except Exception as error:errors.append({'etf_code':jobs[future]['etf_code'],'document_id':jobs[future]['document']['ID'],'error':str(error)})
    (ROOT/'remaining-mapping-evidence.json').write_text(json.dumps({'requested_codes':codes,'selected':chosen,'errors':errors},ensure_ascii=False,indent=2),encoding='utf8')
    print({'requested':len(codes),'selected_documents':len(chosen),'errors':len(errors)})

if __name__=='__main__':main()
