"""Audit CNI mapping candidates against issuer prospectuses at both window ends."""
import hashlib
import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed

from build_universe import ROOT
from collect_split_documents import one as download_document

BASE, END = '2025-12-11', '2026-12-18'
DOCS = ROOT/'announcement-evidence'/'documents'


def compact(s):
    return re.sub(r'\s+', '', s or '').upper()


def find_code_context(text, code, tracking_name):
    # A code anywhere in a long prospectus may be an incidental benchmark or holding.
    # Require it immediately after an explicit tracking-index label.
    patterns = [r'(?:标的|跟踪|目标)指数(?:代码)?[为是:：，、]*.{0,50}?'+re.escape(code),
                r'(?:标的|跟踪|目标)指数.{0,30}?代码[:：，、]*'+re.escape(code),
                r'目标指数代码[:：，、]*'+re.escape(code),
                re.escape(tracking_name)+r'.{0,100}?指数代码[为是:：，、]*'+re.escape(code),
                re.escape(tracking_name)+r'.{0,100}?对应代码[为是:：，、]*'+re.escape(code),
                r'拟合指数代码[:：，、]*'+re.escape(code)]
    return any(re.search(pattern, text) for pattern in patterns)


def document_check(row, tracking_name, index_code):
    path = DOCS/f'{row["ID"]}.txt'
    text = path.read_text(encoding='utf8')
    flat = compact(text)
    needle = compact(tracking_name).replace('（','(').replace('）',')')
    return {'document_id': row['ID'], 'published': row['PUBLISHDATE'][:10],
            'url': f'https://pdf.dfcfw.com/pdf/H2_{row["ID"]}_1.pdf',
            'pdf_sha256': hashlib.sha256((DOCS/f'{row["ID"]}.pdf').read_bytes()).hexdigest(),
            'tracking_name_found': needle in flat.replace('（','(').replace('）',')'),
            'code_literal_found': index_code.upper() in flat,
            'code_in_tracking_context': find_code_context(flat, index_code.upper(),needle)}


def main():
    candidates = [r for r in json.loads((ROOT/'cni-mapping-audit.json').read_text(encoding='utf8'))['records']
                  if r['status']=='issuer_name_and_unique_cni_catalog']
    plans, downloads = [], {}
    for fund in candidates:
        code = fund['etf_code']
        rows = json.loads((ROOT/'announcement-evidence'/'unmapped-legal-lists'/f'{code}.json').read_text(encoding='utf8'))['records']
        docs = sorted((r for r in rows if '招募说明书' in r['TITLE'] and r['PUBLISHDATE'][:10] <= END
                       and ('交易型开放式' in r['TITLE'] or 'ETF' in r['TITLE'])
                       and '联接' not in r['TITLE']),
                      key=lambda r:r['PUBLISHDATE'])
        prior = [r for r in docs if r['PUBLISHDATE'][:10] <= BASE]
        baseline = prior[-1] if prior else None
        latest = docs[-1] if docs else None
        plans.append((fund, baseline, latest))
        if baseline: downloads[baseline['ID']] = baseline
    errors = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {pool.submit(download_document,row): doc_id for doc_id,row in downloads.items()}
        for n,job in enumerate(as_completed(jobs),1):
            try: job.result()
            except Exception as error: errors[jobs[job]] = str(error)[:200]
            if n%50 == 0: print('baseline PDFs',n,'/',len(downloads),'errors',len(errors),flush=True)
    records = []
    for fund,baseline,latest in plans:
        index_code = fund['cni_candidates'][0]['index_code']
        profile_path = ROOT/'profiles'/f'{fund["etf_code"]}.json'
        listed = json.loads(profile_path.read_text(encoding='utf8')).get('listed') if profile_path.exists() else None
        checks = {}
        for role,row in (('baseline',baseline),('latest',latest)):
            if row and row['ID'] not in errors and (DOCS/f'{row["ID"]}.txt').exists():
                checks[role] = document_check(row,fund['tracking_name'],index_code)
            else:
                checks[role] = None
        same = checks['baseline'] and checks['latest'] and all(
            checks[role]['tracking_name_found'] and checks[role]['code_in_tracking_context']
            for role in ('baseline','latest'))
        status = ('two_endpoints_name_and_code_context' if same
                  else 'new_listing_after_base_latest_name_and_code_context'
                  if not baseline and listed and listed > BASE and checks['latest']
                  and checks['latest']['tracking_name_found'] and checks['latest']['code_in_tracking_context']
                  else 'new_listing_after_base_latest_context_review' if not baseline and listed and listed > BASE
                  else 'no_baseline_document' if not baseline
                  else 'document_download_error' if baseline['ID'] in errors
                  else 'endpoint_context_review')
        records.append({'etf_code':fund['etf_code'],'index_code':index_code,
                        'tracking_name':fund['tracking_name'],'listed':listed,
                        'status':status,'documents':checks})
    out={'window':[BASE,END], 'summary':dict(Counter(r['status'] for r in records)),
         'download_errors':errors,'records':records,
         'caution':'Two matching prospectuses are support evidence, not proof of uninterrupted effective mapping; announcement change review remains required.'}
    (ROOT/'cni-document-history-audit.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(out['summary'],ensure_ascii=False),flush=True)


if __name__=='__main__': main()
