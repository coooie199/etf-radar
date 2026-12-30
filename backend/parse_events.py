"""从已归档的东方财富页面提取分红和折算候选，保留待官方公告复核状态。"""
import html
import json
import re
from collections import Counter
from pathlib import Path
from build_universe import ROOT

START, END = '2025-12-11', '2026-12-18'
OUT = ROOT / 'corporate-actions.json'


def cells(row):
    return [html.unescape(re.sub(r'<[^>]*>', '', x)).strip()
            for x in re.findall(r'<td[^>]*>(.*?)</td>', row, re.S | re.I)]


def table_rows(raw, marker):
    match = re.search(r"<table\b[^>]*class=['\"][^'\"]*\b" + marker +
                      r"\b[^'\"]*['\"][^>]*>(.*?)</table>", raw, re.S | re.I)
    if not match:
        return None
    return [cells(row) for row in re.findall(r'<tr[^>]*>(.*?)</tr>', match.group(1), re.S | re.I)]


def parse_file(path):
    code = path.name.split('-')[0]
    raw = path.read_text(encoding='utf8')
    source = f'https://fundf10.eastmoney.com/fhsp_{code}.html'
    records = []
    errors = []
    dividend = table_rows(raw, 'cfxq')
    split = table_rows(raw, 'fhxq')
    if dividend is None or split is None:
        errors.append({'code': code, 'error': 'event table missing'})
    for values in dividend or []:
        if len(values) != 5 or not START <= values[2] <= END:
            continue
        amount = re.search(r'每10份派现金([0-9.]+)元', values[3])
        if not amount:
            errors.append({'code': code, 'row': values, 'error': 'dividend amount unparsed'})
            continue
        records.append({'code': code, 'event_type': 'cash_dividend', 'effective_date': values[2],
                        'registration_date': values[1], 'cash_per_10': amount.group(1),
                        'source': source, 'verification': 'secondary_source_unconfirmed'})
    for values in split or []:
        if len(values) != 4 or not START <= values[1] <= END:
            continue
        ratio = re.fullmatch(r'1:([0-9.]+)', values[3])
        if not ratio or float(ratio.group(1)) <= 0:
            errors.append({'code': code, 'row': values, 'error': 'split ratio unparsed'})
            continue
        records.append({'code': code, 'event_type': 'share_conversion', 'effective_date': values[1],
                        'description': values[2], 'shares_per_old_share': ratio.group(1),
                        'source': source, 'verification': 'secondary_source_unconfirmed'})
    return records, errors


def main():
    records, errors = [], []
    for path in sorted((ROOT / 'fund-history').glob('*-events.html')):
        found, bad = parse_file(path)
        records.extend(found)
        errors.extend(bad)
    counts = dict(Counter(row['event_type'] for row in records))
    OUT.write_text(json.dumps({'range': [START, END], 'counts': counts, 'records': records,
                               'errors': errors, 'note': '二级来源候选；未复核前不得自动调整份额'},
                              ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps({'pages': len(list((ROOT / 'fund-history').glob('*-events.html'))),
                      'counts': counts, 'errors': len(errors)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
