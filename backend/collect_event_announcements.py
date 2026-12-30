"""为份额折算候选收集基金公告目录；公告目录本身不构成比例核实。"""
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from exchange_probe import read
from build_universe import ROOT

OUT = ROOT / 'announcement-evidence' / 'lists'
OUT.mkdir(parents=True, exist_ok=True)


def one(code):
    path = OUT / f'{code}.json'
    if path.exists():
        return json.loads(path.read_text(encoding='utf8'))
    all_rows = []
    pages = []
    total = None
    for page in range(1, 11):
        url = 'https://api.fund.eastmoney.com/f10/JJGG?' + urlencode(
            {'fundcode': code, 'pageIndex': page, 'pageSize': 100, 'type': 2})
        raw = read(url, f'https://fundf10.eastmoney.com/jjgg_{code}_2.html')
        data = json.loads(raw)
        batch = data.get('Data')
        count = data.get('TotalCount')
        if data.get('ErrCode') != 0 or not isinstance(batch, list) or not isinstance(count, int):
            raise ValueError(f'{code} invalid announcement response')
        if total is None:
            total = count
        elif total != count:
            raise ValueError(f'{code} announcement count changed during pagination')
        all_rows.extend(batch)
        pages.append({'url': url, 'sha256': hashlib.sha256(raw.encode('utf8')).hexdigest()})
        if len(all_rows) >= total:
            break
    if len(all_rows) != total:
        raise ValueError(f'{code} incomplete announcement pages {len(all_rows)}/{total}')
    result = {'code': code, 'retrieved_at_utc': datetime.now(timezone.utc).isoformat(),
              'total_count': total, 'pages': pages, 'records': all_rows}
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
    return result


def main():
    events = json.loads((ROOT / 'corporate-actions.json').read_text(encoding='utf8'))['records']
    codes = sorted({e['code'] for e in events if e['event_type'] == 'share_conversion'})
    results, errors = [], []
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {pool.submit(one, code): code for code in codes}
        for n, job in enumerate(as_completed(jobs), 1):
            try:
                results.append(job.result())
            except Exception as exc:
                errors.append({'code': jobs[job], 'error': str(exc)})
            if n % 10 == 0:
                print('announcements', n, '/', len(codes), 'errors', len(errors), flush=True)
    (ROOT / 'event-announcement-status.json').write_text(json.dumps(
        {'codes': len(codes), 'ok': len(results), 'errors': errors}, ensure_ascii=False, indent=2), encoding='utf8')
    print('DONE', len(results), 'errors', len(errors), flush=True)


if __name__ == '__main__':
    main()
