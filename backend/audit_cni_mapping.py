"""Compare unmapped ETF prospectus evidence with the official CNI index catalog."""
import json
import re
from collections import Counter, defaultdict
from datetime import date

import requests

from build_universe import ROOT

URL = 'https://www.cnindex.com.cn/index/indexList?channelCode=-1&rows=2000&pageNum=1'


def norm(value):
    value = (value or '').replace('（', '(').replace('）', ')').upper()
    return re.sub(r'[\s·・()（）]', '', value)


def main():
    response = requests.get(URL, timeout=30)
    response.raise_for_status()
    payload = response.json()
    catalog = payload['data']['rows']
    if len(catalog) != payload['data']['total']:
        raise RuntimeError('CNI catalog pagination incomplete')
    (ROOT / 'cni-index-catalog.json').write_text(json.dumps({
        'source': URL, 'fetched_date': str(date.today()), 'total': len(catalog),
        'rows': catalog}, ensure_ascii=False, indent=2), encoding='utf8')

    names = defaultdict(list)
    for row in catalog:
        for field in ('indexname', 'indexfullcname'):
            key = norm(row.get(field))
            if key:
                names[key].append(row)

    source = json.loads((ROOT / 'unmapped-prospectus-audit.json').read_text(encoding='utf8'))
    prospectus = {item['code']: item for item in source['records']}
    records = []
    for fund in source['records']:
        key = norm(fund.get('secondary_tracking_name'))
        matches = {row['indexcode']: row for row in names.get(key, [])}
        candidates = []
        for code, row in matches.items():
            candidates.append({'index_code': code, 'index_name': row.get('indexname'),
                               'index_full_name': row.get('indexfullcname')})
        supported = fund.get('prospectus_tracking_name_found') is True
        code_literal_in_document = None
        if supported and len(candidates) == 1:
            document_id = prospectus[fund['code']].get('document_id')
            document_path = ROOT/'announcement-evidence'/'documents'/f'{document_id}.txt'
            if document_path.exists():
                document_text = document_path.read_text(encoding='utf8')
                code_literal_in_document = candidates[0]['index_code'] in document_text.upper()
        status = ('issuer_name_and_unique_cni_catalog' if supported and len(candidates) == 1
                  else 'name_not_in_prospectus' if not supported
                  else 'multiple_catalog_matches' if len(candidates) > 1
                  else 'no_exact_cni_catalog_match')
        records.append({'etf_code': fund['code'], 'tracking_name': fund.get('secondary_tracking_name'),
                        'status': status, 'cni_candidates': candidates,
                        'candidate_code_literal_in_issuer_document': code_literal_in_document,
                        'issuer_document_url': fund.get('document_url'),
                        'issuer_document_date': fund.get('document_date')})
    out = {'catalog_source': URL, 'catalog_total': len(catalog),
           'summary': dict(Counter(row['status'] for row in records)),
           'unique_candidates_with_code_literal_in_issuer_document': sum(
               row['candidate_code_literal_in_issuer_document'] is True for row in records),
           'note': 'Unique name match is a candidate only. Check code in issuer document and effective date before production mapping.',
           'records': records}
    (ROOT / 'cni-mapping-audit.json').write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps(out['summary'], ensure_ascii=False))


if __name__ == '__main__':
    main()
