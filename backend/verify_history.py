"""抽样对照历史库与原始交易所份额、基金净值文件。"""
import json
import random
import sqlite3
from decimal import Decimal
from pathlib import Path
from build_universe import ROOT


def main():
    db = sqlite3.connect(ROOT / 'history.sqlite')
    rng = random.Random(5008)
    sz = {(r['code'], r['date']): r for r in json.loads((ROOT / 'szse-shares.json').read_text(encoding='utf8'))}
    details = []
    for exchange in ('SSE', 'SZSE'):
        population = db.execute('''SELECT s.code,s.date,s.shares,s.raw_value,s.raw_unit,s.conversion,s.source,n.nav
            FROM shares s JOIN nav n ON s.code=n.code AND s.date=n.date
            WHERE s.exchange=? ORDER BY s.code,s.date''', (exchange,)).fetchall()
        for code, day, shares, raw_value, unit, conversion, source, nav in rng.sample(population, 10):
            if exchange == 'SSE':
                raw = json.loads(Path(source).read_text(encoding='utf8'))
                source_row = next(r for r in raw['result'] if r['SEC_CODE'] == code and r['STAT_DATE'] == day)
                original = Decimal(str(source_row['TOT_VOL']).replace(',', ''))
                expected = original * 10000
                assert unit == '万份' and conversion == '×10000'
            else:
                original = Decimal(str(sz[code, day]['shares']).replace(',', ''))
                expected = original
                assert unit == '份' and conversion == '×1'
            assert Decimal(raw_value) == original
            assert Decimal(shares) == expected
            fund = json.loads((ROOT / 'fund-history' / f'{code}.json').read_text(encoding='utf8'))
            nav_source = next(r['DWJZ'] for r in fund['nav_rows'] if r['FSRQ'] == day)
            assert Decimal(nav) == Decimal(str(nav_source).replace(',', ''))
            details.append({'exchange': exchange, 'code': code, 'date': day,
                            'source_shares': str(original), 'source_unit': unit,
                            'normalized_shares': shares, 'source_nav': str(nav_source)})
    db.close()
    output = {'seed': 5008, 'sample_count': len(details), 'result': 'PASS', 'samples': details}
    (ROOT / 'history-sample-verification.json').write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding='utf8')
    print('PASS', len(details), 'raw shares and NAV checks')


if __name__ == '__main__':
    main()
