"""对照 AKShare 使用的东方财富指数日 K 接口；仅生成探测证据。"""
import json
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from build_universe import ROOT

URL = 'https://push2his.eastmoney.com/api/qt/stock/kline/get'


def fetch(code, market):
    params = {'secid': f'{market}.{code}', 'ut': '7eea3edcaed734bea9cbfc24409ed989',
              'fields1': 'f1,f2,f3,f4,f5,f6', 'fields2': 'f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61',
              'klt': '101', 'fqt': '0', 'beg': '20251211', 'end': '20261218'}
    url = URL + '?' + urlencode(params)
    error = None
    for attempt in range(3):
        try:
            req = Request(url, headers={'User-Agent': 'Mozilla/5.0', 'Referer': 'https://quote.eastmoney.com/'})
            with urlopen(req, timeout=15) as response:
                data = json.load(response)
            inner = data.get('data')
            if not isinstance(inner, dict) or not isinstance(inner.get('klines'), list) or not inner['klines']:
                return {'code': code, 'market': market, 'status': 'empty', 'url': url}
            points = {row.split(',')[0].replace('-', ''): float(row.split(',')[2]) for row in inner['klines']}
            return {'code': code, 'market': market, 'status': 'ok', 'name': inner.get('name'),
                    'points': points, 'url': url}
        except Exception as exc:
            error = str(exc)
            time.sleep(attempt + 1)
    return {'code': code, 'market': market, 'status': 'error', 'error': error, 'url': url}


def main():
    catalog = json.loads((ROOT / 'all-index-catalog.json').read_text(encoding='utf8'))
    by_code = {item['code']: item for item in catalog['records']}
    selected = ['930598', '930050', '931165', '931166', '000001', 'H30182']
    results = []
    for code in selected:
        markets = [2] if code.startswith(('93', 'H')) else [1]
        for market in markets:
            item = fetch(code, market)
            official = {row['tradeDate']: float(row['close']) for row in by_code.get(code, {}).get('points', [])}
            if item['status'] == 'ok' and official:
                common = sorted(set(item['points']) & set(official))
                item['comparison'] = {'common_dates': len(common),
                                      'maximum_absolute_close_difference': max(abs(item['points'][d] - official[d]) for d in common) if common else None}
            if item['status'] == 'ok':
                item['count'] = len(item['points'])
                item['last'] = list(item['points'].items())[-1]
                del item['points']
            results.append(item)
            print(code, market, item['status'], item.get('comparison'), flush=True)
    (ROOT / 'alternative-index-probe.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf8')


if __name__ == '__main__':
    main()
