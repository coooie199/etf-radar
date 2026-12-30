"""归档基期和近期招募说明书，供逐只ETF核对历史跟踪指数。"""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from build_universe import ROOT
from collect_split_documents import one

BASE, END = '2025-12-11', '2026-12-18'


def selected(mapping):
    code = mapping['code']
    records = json.loads((ROOT / 'announcement-evidence' / 'mapping-lists' / f'{code}.json').read_text(encoding='utf8'))['records']
    docs = sorted((r for r in records if '招募说明书' in r['TITLE'] and r['PUBLISHDATE'][:10] <= END),
                  key=lambda r: r['PUBLISHDATE'])
    output = []
    prior = [r for r in docs if r['PUBLISHDATE'][:10] <= BASE]
    if mapping['product']['inceptionDate'] <= BASE and prior:
        output.append(('baseline', prior[-1]))
    if docs:
        output.append(('latest', docs[-1]))
    return output


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--limit', type=int)
    args = parser.parse_args()
    mappings = [x for x in json.loads((ROOT / 'official-mappings.json').read_text(encoding='utf8'))['records']
                if x['product'].get('assetClassEn') == 'Equity']
    mappings.sort(key=lambda x: x['code'])
    if args.limit:
        mappings = mappings[:args.limit]
    plans = [{'code': x['code'], 'index_code': x['official_index_code'],
              'inception': x['product']['inceptionDate'], 'role': role,
              'document_id': row['ID'], 'published': row['PUBLISHDATE'][:10]}
             for x in mappings for role, row in selected(x)]
    docs = {row['ID']: row for x in mappings for _, row in selected(x)}
    (ROOT / 'mapping-document-plan.json').write_text(json.dumps({'etfs': len(mappings),
        'selected_documents': len(docs), 'plans': plans}, ensure_ascii=False, indent=2), encoding='utf8')
    rows = list(docs.items())
    errors = []
    done = 0
    for offset in range(0, len(rows), 20):
        batch = rows[offset:offset+20]
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = {pool.submit(one, doc): doc_id for doc_id, doc in batch}
            for job in as_completed(jobs):
                try:
                    job.result()
                    done += 1
                except Exception as exc:
                    errors.append({'id': jobs[job], 'error': str(exc)})
        if (offset + len(batch)) % 100 == 0 or errors:
            print('mapping PDFs', offset + len(batch), '/', len(rows), 'errors', len(errors), flush=True)
        if any('403' in e['error'] for e in errors):
            print('upstream 403; stopped', flush=True)
            break
    (ROOT / 'mapping-document-status.json').write_text(json.dumps(
        {'target': len(rows), 'completed_this_run': done, 'errors': errors}, ensure_ascii=False, indent=2), encoding='utf8')
    print('DONE', done, 'target', len(rows), 'errors', len(errors), flush=True)


if __name__ == '__main__':
    main()
