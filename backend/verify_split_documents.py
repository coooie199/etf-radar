"""公告原文自动对照：基金代码、折算日、比例及交易所份额跳变。"""
import json
import re
import sqlite3
from datetime import date
from decimal import Decimal
from pathlib import Path
from build_universe import ROOT

DOCS = ROOT / 'announcement-evidence' / 'documents'


def normalized(path):
    return re.sub(r'\s+', '', path.read_text(encoding='utf8')).replace('：', ':').replace('∶', ':')


def contains_date(text, value):
    d = date.fromisoformat(value)
    return any(form in text for form in (value, f'{d.year}年{d.month}月{d.day}日',
                                         f'{d.year}年{d.month:02d}月{d.day:02d}日'))


def ratio_hits(text, expected):
    values = [Decimal(value) for value in re.findall(r'1:([0-9]+(?:\.[0-9]+)?)', text)]
    values += [Decimal(value) for value in re.findall(
        r'比例(?:为|是|=)(?:1:)?([0-9]+(?:\.[0-9]+)?)', text)]
    tolerance = max(Decimal('0.0001'), expected * Decimal('0.0001'))
    return sorted({str(value) for value in values if abs(value - expected) <= tolerance},
                  key=lambda x: (-len(x.split('.')[-1]) if '.' in x else 0, x))


def announced_post_total(text):
    values = re.findall(r'(?:拆分|折算|合并)后.{0,50}?份额总(?:额|数)为([0-9,.]+)份', text)
    return str(Decimal(values[0].replace(',', ''))) if values else None


def main():
    events = [x for x in json.loads((ROOT / 'corporate-actions.json').read_text(encoding='utf8'))['records']
              if x['event_type'] == 'share_conversion']
    db = sqlite3.connect(ROOT / 'history.sqlite')
    results = []
    for event in events:
        code, day = event['code'], event['effective_date']
        rows = json.loads((ROOT / 'announcement-evidence' / 'lists' / f'{code}.json').read_text(encoding='utf8'))['records']
        close = [r for r in rows if any(k in r.get('TITLE', '') for k in ('拆分', '折算', '合并'))
                 and abs((date.fromisoformat(r['PUBLISHDATE'][:10]) - date.fromisoformat(day)).days) <= 30]
        documents = []
        for row in close:
            path = DOCS / (row['ID'] + '.txt')
            text = normalized(path)
            documents.append({'id': row['ID'], 'title': row['TITLE'], 'published': row['PUBLISHDATE'][:10],
                              'url': f'https://pdf.dfcfw.com/pdf/H2_{row["ID"]}_1.pdf',
                              'code_found': code in text, 'date_found': contains_date(text, day),
                              'ratio_hits': ratio_hits(text, Decimal(event['shares_per_old_share'])),
                              'announced_post_shares': announced_post_total(text) if '结果' in row['TITLE'] else None})
        result_docs = [r for r in documents if '结果' in r['title']]
        result_match = any(r['code_found'] and r['date_found'] and r['ratio_hits'] for r in result_docs)
        exact_factor = next((r['ratio_hits'][0] for r in result_docs
                             if r['code_found'] and r['date_found'] and r['ratio_hits']), None)
        share_rows = db.execute('SELECT date,shares FROM shares WHERE code=? AND date<=? ORDER BY date DESC LIMIT 2',
                                (code, day)).fetchall()
        has_event_day = bool(share_rows and share_rows[0][0] == day and len(share_rows) == 2)
        actual_ratio = str(Decimal(share_rows[0][1]) / Decimal(share_rows[1][1])) if has_event_day and Decimal(share_rows[1][1]) else None
        expected = Decimal(event['shares_per_old_share'])
        ratio_deviation = str(abs(Decimal(actual_ratio) / expected - 1)) if actual_ratio else None
        announced_post = next((r['announced_post_shares'] for r in result_docs
                               if r['announced_post_shares']), None)
        post_difference = str(abs(Decimal(announced_post) - Decimal(share_rows[0][1]))) if announced_post and has_event_day else None
        results.append({'code': code, 'candidate_date': day, 'candidate_factor': event['shares_per_old_share'],
                        'result_document_fields_match': result_match,
                        'result_document_factor': exact_factor,
                        'announced_post_shares': announced_post, 'post_total_vs_exchange_difference_shares': post_difference,
                        'documents': documents, 'exchange_shares': share_rows,
                        'observed_share_ratio': actual_ratio, 'relative_ratio_deviation': ratio_deviation,
                        'status': 'announcement_fields_matched' if result_match else 'manual_review_needed'})
    db.close()
    summary = {'events': len(results), 'result_document_fields_matched': sum(r['result_document_fields_match'] for r in results),
               'share_day_present': sum(r['observed_share_ratio'] is not None for r in results),
               'ratio_within_5pct': sum(r['relative_ratio_deviation'] is not None and Decimal(r['relative_ratio_deviation']) <= Decimal('0.05') for r in results),
               'announced_post_total_parsed': sum(r['announced_post_shares'] is not None for r in results),
               'post_total_within_50_shares': sum(r['post_total_vs_exchange_difference_shares'] is not None
                                                  and Decimal(r['post_total_vs_exchange_difference_shares']) <= 50 for r in results)}
    output = {'summary': summary, 'records': results,
              'caution': '自动字段核对不等于人工公告复核；计算前须确认份额口径和事件生效日。'}
    (ROOT / 'split-announcement-verification.json').write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding='utf8')
    machine_checked = [{'code': r['code'], 'effective_date': r['candidate_date'],
                        'shares_per_old_share': r['result_document_factor'],
                        'event_type': 'share_conversion',
                        'verification_status': 'issuer_announcement_fields_machine_checked',
                        'announcement_urls': [d['url'] for d in r['documents'] if '结果' in d['title']],
                        'post_total_vs_exchange_difference_shares': r['post_total_vs_exchange_difference_shares']}
                       for r in results if r['result_document_fields_match']]
    (ROOT / 'corporate-actions-machine-checked.json').write_text(json.dumps(
        {'records': machine_checked, 'note': '只包含公告原文字段机器核对结果；异常与映射仍需复核'},
        ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps(summary, ensure_ascii=False))
    print('manual_review', [(r['code'], r['candidate_date']) for r in results if not r['result_document_fields_match']][:20])


if __name__ == '__main__':
    main()
