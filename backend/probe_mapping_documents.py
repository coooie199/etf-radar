"""抽样检查招募说明书是否能提供历史跟踪指数证据。"""
import json
import random
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from build_universe import ROOT
from collect_split_documents import one, DIR

BASE = '2025-12-11'
END = '2026-12-18'


def selected_documents(mapping):
    code = mapping['code']
    records = json.loads((ROOT / 'announcement-evidence' / 'mapping-lists' / f'{code}.json').read_text(encoding='utf8'))['records']
    prospectuses = sorted([r for r in records if '招募说明书' in r['TITLE'] and r['PUBLISHDATE'][:10] <= END],
                          key=lambda r: r['PUBLISHDATE'])
    old = mapping['product']['inceptionDate'] <= BASE
    anchor = [r for r in prospectuses if r['PUBLISHDATE'][:10] <= BASE]
    result = []
    if old and anchor:
        result.append(('baseline', anchor[-1]))
    if prospectuses:
        result.append(('latest', prospectuses[-1]))
    return result


def main():
    maps = [x for x in json.loads((ROOT / 'official-mappings.json').read_text(encoding='utf8'))['records']
            if x['product'].get('assetClassEn') == 'Equity']
    rng = random.Random(5008)
    old = rng.sample([x for x in maps if x['product']['inceptionDate'] <= BASE], 10)
    new = rng.sample([x for x in maps if x['product']['inceptionDate'] > BASE], 10)
    plans = [(m, role, doc) for m in old + new for role, doc in selected_documents(m)]
    unique = {doc['ID']: doc for _, _, doc in plans}
    errors = []
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {pool.submit(one, doc): doc_id for doc_id, doc in unique.items()}
        for job in as_completed(jobs):
            try:
                job.result()
            except Exception as exc:
                errors.append({'id': jobs[job], 'error': str(exc)})
    output = []
    for m, role, doc in plans:
        path = DIR / (doc['ID'] + '.txt')
        if not path.exists():
            continue
        text = re.sub(r'\s+', '', path.read_text(encoding='utf8'))
        name = re.sub(r'\s+', '', m['index_name'])
        output.append({'code': m['code'], 'index_code': m['official_index_code'],
                       'index_name': m['index_name'], 'inception': m['product']['inceptionDate'],
                       'document_role': role, 'published': doc['PUBLISHDATE'][:10],
                       'document_id': doc['ID'], 'index_name_found': name in text,
                       'index_code_found': m['official_index_code'] in text})
    result = {'sample_seed': 5008, 'etfs': 20, 'document_checks': output, 'errors': errors}
    (ROOT / 'mapping-document-pilot.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
    print('documents', len(output), 'index name found', sum(x['index_name_found'] for x in output),
          'index code found', sum(x['index_code_found'] for x in output), 'errors', len(errors))


if __name__ == '__main__':
    main()
