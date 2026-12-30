"""Archive CNI history for exact-name mapping candidates without publishing mappings."""
import json
import time
from pathlib import Path

import requests

from build_universe import ROOT

URL = 'https://hq.cnindex.com.cn/market/market/getIndexDailyDataWithDataFormat'
START, END = '2025-12-11', '2026-12-18'


def main():
    audit = json.loads((ROOT/'cni-mapping-audit.json').read_text(encoding='utf8'))
    codes = sorted({r['cni_candidates'][0]['index_code'] for r in audit['records']
                    if r['status']=='issuer_name_and_unique_cni_catalog'})
    directory = ROOT/'industry-raw'/'cni-index'
    directory.mkdir(parents=True, exist_ok=True)
    results = []
    session = requests.Session()
    for code in codes:
        path = directory/f'{code}.json'
        try:
            if path.exists():
                payload = json.loads(path.read_text(encoding='utf8'))
            else:
                response = session.get(URL, params={'indexCode':code,'startDate':START,
                                                     'endDate':END,'frequency':'day'}, timeout=30)
                response.raise_for_status()
                payload = response.json()
                if payload.get('code') != 200:
                    raise ValueError(str(payload.get('message')))
                path.write_text(json.dumps({'source_url':response.url,'response':payload},
                                           ensure_ascii=False),encoding='utf8')
                time.sleep(0.15)
            inner = payload.get('response',payload)
            rows = inner.get('data',{}).get('data',[])
            dates = {r[0] for r in rows}
            results.append({'code':code,'rows':len(rows),'baseline':START in dates,'end':END in dates,
                            'status':'ok' if rows else 'empty'})
        except Exception as error:
            results.append({'code':code,'status':'error','error':str(error)[:200]})
    out={'source':URL,'start':START,'end':END,'results':results,
         'note':'These index prices do not validate ETF-to-index mappings.'}
    (ROOT/'cni-history-coverage.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({'codes':len(codes),'ok':sum(r['status']=='ok' for r in results),
                      'both_endpoints':sum(r.get('baseline') and r.get('end') for r in results),
                      'errors':sum(r['status']=='error' for r in results)},ensure_ascii=False))


if __name__=='__main__':
    main()
