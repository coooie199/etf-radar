"""只读复查最新日净值缺口，保存直接请求的响应证据。"""
import hashlib
import json
from datetime import datetime, timezone
from exchange_probe import read
from build_universe import ROOT

CODES = ('159100', '159655', '512970', '513100', '513300', '530080', '563280')


def main():
    records = []
    for code in CODES:
        url = (f'https://api.fund.eastmoney.com/f10/lsjz?fundCode={code}'
               '&pageIndex=1&pageSize=20&startDate=2026-12-01&endDate=2026-12-18')
        raw = read(url, f'https://fundf10.eastmoney.com/jjjz_{code}.html')
        data = json.loads(raw)
        rows = (data.get('Data') or {}).get('LSJZList') or []
        records.append({'code': code, 'url': url, 'checked_at_utc': datetime.now(timezone.utc).isoformat(),
                        'raw_sha256': hashlib.sha256(raw.encode('utf8')).hexdigest(),
                        'total_count': data.get('TotalCount'), 'latest_nav_date': rows[0].get('FSRQ') if rows else None,
                        'raw_response': data})
    (ROOT / 'nav-latest-recheck.json').write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding='utf8')
    print([(x['code'], x['latest_nav_date']) for x in records])


if __name__ == '__main__':
    main()
