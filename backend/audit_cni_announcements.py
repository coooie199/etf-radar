"""Screen all-category issuer announcement titles for CNI candidate mapping changes."""
import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed

from build_universe import ROOT
from collect_mapping_announcements import one

BASE, END = '2025-12-11', '2026-12-18'
OUT = ROOT/'announcement-evidence'/'unmapped-all-lists'
OUT.mkdir(parents=True, exist_ok=True)
CHANGE = re.compile(r'(?:变更|更换|调整|修订|修改).{0,30}(?:标的指数|跟踪指数|指数名称|业绩比较基准|指数编制)|'
                    r'(?:标的指数|跟踪指数|指数名称|业绩比较基准|指数编制).{0,30}(?:变更|更换|调整|修订|修改)')


def main():
    candidates = [r for r in json.loads((ROOT/'cni-mapping-audit.json').read_text(encoding='utf8'))['records']
                  if r['status']=='issuer_name_and_unique_cni_catalog']
    errors = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {pool.submit(one,r['etf_code'],0,OUT):r['etf_code'] for r in candidates}
        for n,job in enumerate(as_completed(jobs),1):
            try: job.result()
            except Exception as error: errors[jobs[job]] = str(error)[:200]
            if n%50==0: print('all announcement lists',n,'/',len(jobs),'errors',len(errors),flush=True)
    records=[]
    for fund in candidates:
        code=fund['etf_code'];path=OUT/f'{code}.json'
        if not path.exists():
            records.append({'etf_code':code,'status':'list_error','error':errors.get(code)});continue
        data=json.loads(path.read_text(encoding='utf8'))
        flags=[]
        for row in data['records']:
            day=row['PUBLISHDATE'][:10]
            if BASE <= day <= END and CHANGE.search(row['TITLE']):
                flags.append({'date':day,'title':row['TITLE'],'document_id':row['ID'],
                              'url':f'https://pdf.dfcfw.com/pdf/H2_{row["ID"]}_1.pdf'})
        records.append({'etf_code':code,'status':'title_review' if flags else 'no_change_title_found',
                        'announcement_count':len(data['records']),'flags':flags})
    result={'window':[BASE,END],'summary':dict(Counter(r['status'] for r in records)),
            'records':records,'errors':errors,
            'caution':'Title scan may miss index changes and flagged titles require document review.'}
    (ROOT/'cni-announcement-audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(result['summary'],ensure_ascii=False),flush=True)


if __name__=='__main__': main()
