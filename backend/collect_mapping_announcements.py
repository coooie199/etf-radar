"""采集已官方映射股票ETF的法律文件公告目录，用于查历史跟踪指数证据。"""
import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from urllib.parse import urlencode
from exchange_probe import read
from build_universe import ROOT

OUT = ROOT / 'announcement-evidence' / 'mapping-lists'


def one(code, category, out):
    path = out / f'{code}.json'
    if path.exists():
        return json.loads(path.read_text(encoding='utf8'))
    rows, pages, total = [], [], None
    page_size = 100 if category == 0 else 1000
    for page in range(1, 101):
        url = 'https://api.fund.eastmoney.com/f10/JJGG?' + urlencode(
            {'fundcode': code, 'pageIndex': page, 'pageSize': page_size, 'type': category})
        raw = read(url, f'https://fundf10.eastmoney.com/jjgg_{code}_{category}.html')
        data = json.loads(raw)
        batch, count = data.get('Data'), data.get('TotalCount')
        if data.get('ErrCode') != 0 or not isinstance(batch, list) or not isinstance(count, int):
            raise ValueError(f'{code} invalid legal-document response')
        if total is None:
            total = count
        elif count != total:
            raise ValueError(f'{code} count changed during pagination')
        rows.extend(batch)
        pages.append({'url': url, 'sha256': hashlib.sha256(raw.encode('utf8')).hexdigest()})
        if len(batch) == 0 and len(rows) < total:
            raise ValueError(f'{code} pagination ended early {len(rows)}/{total}')
        if len(rows) >= total:
            break
    if len(rows) != total:
        raise ValueError(f'{code} incomplete legal-document pages {len(rows)}/{total}')
    result = {'code': code, 'retrieved_at_utc': datetime.now(timezone.utc).isoformat(),
              'total_count': total, 'pages': pages, 'records': rows}
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--limit', type=int, help='pilot only; omit for full mapped equity set')
    parser.add_argument('--all', action='store_true', help='fetch all announcement categories, not only legal documents')
    args = parser.parse_args()
    category = 0 if args.all else 1
    out = ROOT / 'announcement-evidence' / ('mapping-all-lists' if args.all else 'mapping-lists')
    out.mkdir(parents=True, exist_ok=True)
    mappings = json.loads((ROOT / 'official-mappings.json').read_text(encoding='utf8'))['records']
    codes = sorted({x['code'] for x in mappings if x['product'].get('assetClassEn') == 'Equity'})
    if args.limit:
        codes = codes[:args.limit]
    errors = []
    done = 0
    for offset in range(0, len(codes), 20):
        batch = codes[offset:offset+20]
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = {pool.submit(one, code, category, out): code for code in batch}
            for job in as_completed(jobs):
                try:
                    job.result()
                    done += 1
                except Exception as exc:
                    errors.append({'code': jobs[job], 'error': str(exc)})
        if (offset + len(batch)) % 100 == 0 or errors:
            print('mapping lists', offset + len(batch), '/', len(codes), 'errors', len(errors), flush=True)
        if any('403' in e['error'] for e in errors):
            print('upstream 403; stopped', flush=True)
            break
    (ROOT / ('mapping-all-announcement-status.json' if args.all else 'mapping-announcement-status.json')).write_text(json.dumps({'target': len(codes),
        'ok_in_this_run': done, 'cached_files': len(list(out.glob('*.json'))), 'errors': errors},
        ensure_ascii=False, indent=2), encoding='utf8')
    print('DONE', done, 'cached', len(list(out.glob('*.json'))), 'errors', len(errors), flush=True)


if __name__ == '__main__':
    main()
