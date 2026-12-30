"""归档份额折算候选对应的基金管理人公告 PDF 与可搜索文本。"""
import hashlib
import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen
from build_universe import ROOT

DIR = ROOT / 'announcement-evidence' / 'documents'
DIR.mkdir(parents=True, exist_ok=True)
KEYWORDS = ('拆分', '折算', '合并')


def candidates(event):
    data = json.loads((ROOT / 'announcement-evidence' / 'lists' / (event['code'] + '.json')).read_text(encoding='utf8'))
    day = date.fromisoformat(event['effective_date'])
    return [row for row in data['records'] if any(k in row.get('TITLE', '') for k in KEYWORDS)
            and abs((date.fromisoformat(row['PUBLISHDATE'][:10]) - day).days) <= 30]


def one(row):
    document_id = row['ID']
    if not re.fullmatch(r'AN\d+', document_id):
        raise ValueError('invalid document ID')
    url = f'https://pdf.dfcfw.com/pdf/H2_{document_id}_1.pdf'
    pdf = DIR / (document_id + '.pdf')
    txt = DIR / (document_id + '.txt')
    if not pdf.exists():
        req = Request(url, headers={'User-Agent': 'Mozilla/5.0', 'Referer': 'https://fundf10.eastmoney.com/'})
        with urlopen(req, timeout=25) as response:
            raw = response.read()
        if not raw.startswith(b'%PDF-'):
            raise ValueError(f'{document_id} not PDF')
        pdf.write_bytes(raw)
    raw = pdf.read_bytes()
    if not raw.startswith(b'%PDF-'):
        raise ValueError(f'{document_id} bad PDF cache')
    if not txt.exists():
        subprocess.run(['pdftotext', '-layout', '-enc', 'UTF-8', str(pdf), str(txt)],
                       check=True, capture_output=True, timeout=25)
    content = txt.read_text(encoding='utf8')
    if len(content.strip()) < 100:
        raise ValueError(f'{document_id} extracted text too short')
    return {'id': document_id, 'url': url, 'title': row['TITLE'], 'published': row['PUBLISHDATE'][:10],
            'pdf': str(pdf), 'text': str(txt), 'sha256': hashlib.sha256(raw).hexdigest(),
            'text_length': len(content)}


def main():
    events = [x for x in json.loads((ROOT / 'corporate-actions.json').read_text(encoding='utf8'))['records']
              if x['event_type'] == 'share_conversion']
    selected = {row['ID']: row for event in events for row in candidates(event)}
    results, errors = [], []
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = {pool.submit(one, row): document_id for document_id, row in selected.items()}
        for n, job in enumerate(as_completed(jobs), 1):
            try:
                results.append(job.result())
            except Exception as exc:
                errors.append({'id': jobs[job], 'error': str(exc)})
            if n % 20 == 0:
                print('documents', n, '/', len(selected), 'errors', len(errors), flush=True)
    (ROOT / 'split-document-status.json').write_text(json.dumps({'selected': len(selected),
        'ok': len(results), 'errors': errors, 'documents': results}, ensure_ascii=False, indent=2), encoding='utf8')
    print('DONE', len(results), 'errors', len(errors), flush=True)


if __name__ == '__main__':
    main()
