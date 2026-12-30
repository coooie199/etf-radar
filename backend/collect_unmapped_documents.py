"""为股票相关未映射 ETF 收集法律文件目录和最新招募说明书。"""
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from build_universe import ROOT
from collect_mapping_announcements import one as listing
from collect_split_documents import one as document

LISTS=ROOT/'announcement-evidence'/'unmapped-legal-lists'
LISTS.mkdir(parents=True,exist_ok=True)

def main():
    rows=[x for x in json.loads((ROOT/'unmapped-etf-audit.json').read_text(encoding='utf8'))['records'] if x['candidate_group']=='stock_related_candidate']
    errors=[]; selected=[]
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs={pool.submit(listing,r['code'],1,LISTS):r for r in rows}
        for n,job in enumerate(as_completed(jobs),1):
            fund=jobs[job]
            try:
                data=job.result()
                docs=sorted([x for x in data['records'] if '招募说明书' in x['TITLE'] and x['PUBLISHDATE'][:10]<='2026-12-18'],key=lambda x:x['PUBLISHDATE'])
                if docs:selected.append({'code':fund['code'],'tracking_name':fund['secondary_tracking_name'],'document':docs[-1]})
                else:errors.append({'code':fund['code'],'error':'no prospectus found'})
            except Exception as exc:errors.append({'code':fund['code'],'error':str(exc)})
            if n%100==0:print('unmapped lists',n,'/',len(rows),'errors',len(errors),flush=True)
    unique={x['document']['ID']:x['document'] for x in selected}
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs={pool.submit(document,r):doc_id for doc_id,r in unique.items()}
        for n,job in enumerate(as_completed(jobs),1):
            try:job.result()
            except Exception as exc:errors.append({'id':jobs[job],'error':str(exc)})
            if n%100==0:print('unmapped PDFs',n,'/',len(unique),'errors',len(errors),flush=True)
    (ROOT/'unmapped-document-status.json').write_text(json.dumps({'target':len(rows),'selected':selected,'errors':errors},ensure_ascii=False,indent=2),encoding='utf8')
    print('DONE',len(selected),'documents',len(unique),'errors',len(errors),flush=True)

if __name__=='__main__':main()
