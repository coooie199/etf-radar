"""只读检查当前数据能否满足各窗口的ETF资金流和指数涨跌计算。"""
import json
import sqlite3
from collections import Counter, defaultdict
from build_universe import ROOT


def main():
    db = sqlite3.connect(ROOT / 'history.sqlite')
    all_dates = [row[0] for row in db.execute('SELECT DISTINCT date FROM shares ORDER BY date DESC LIMIT 21')]
    dates = list(reversed(all_dates))
    first, last = dates[0], dates[-1]
    shares = defaultdict(set)
    nav = defaultdict(set)
    index = defaultdict(set)
    for code, date in db.execute('SELECT code,date FROM shares WHERE date>=? AND date<=?', (first, last)):
        shares[code].add(date)
    for code, date in db.execute('SELECT code,date FROM nav WHERE date>=? AND date<=?', (first, last)):
        nav[code].add(date)
    for code, date in db.execute('SELECT code,date FROM idx WHERE date>=? AND date<=?', (first, last)):
        index[code].add(date)
    db.close()
    maps = [row for row in json.loads((ROOT / 'official-mappings.json').read_text(encoding='utf8'))['records']
            if row['product'].get('assetClassEn') == 'Equity']
    events = json.loads((ROOT / 'corporate-actions.json').read_text(encoding='utf8'))['records']
    changes = json.loads((ROOT / 'verified-mapping-changes.json').read_text(encoding='utf8'))['records']
    output = {'as_of': last, 'mapped_equity_etfs': len(maps), 'windows': {}}
    for n in (1, 5, 10, 20):
        window = dates[-n-1:]
        base = window[0]
        changed_indices = {x['official_index_code'] for x in changes if base < x['effective_date'] <= last}
        member_status = []
        for row in maps:
            code, idx = row['code'], row['official_index_code']
            fund_complete = set(window) <= shares[code] and set(window) <= nav[code]
            index_endpoints = {base, last} <= index[idx]
            index_all_days = set(window) <= index[idx]
            member_status.append({'etf': code, 'index': idx, 'fund_complete': fund_complete,
                                  'index_endpoints': index_endpoints, 'index_all_days': index_all_days,
                                  'index_change_in_window': idx in changed_indices,
                                  'candidate_split': any(e['code'] == code and e['event_type'] == 'share_conversion'
                                                         and base < e['effective_date'] <= last for e in events)})
        groups = defaultdict(list)
        for row in member_status:
            groups[row['index']].append(row)
        stats = {'base_date': base, 'window_dates': window, 'official_current_mapped_equity_etfs': len(member_status),
                 'index_groups': len(groups),
                 'etfs_with_complete_shares_nav': sum(r['fund_complete'] for r in member_status),
                 'etfs_with_index_endpoints': sum(r['index_endpoints'] for r in member_status),
                 'etfs_with_both': sum(r['fund_complete'] and r['index_endpoints'] for r in member_status),
                 'etfs_with_both_and_no_known_index_change': sum(r['fund_complete'] and r['index_endpoints']
                                                                   and not r['index_change_in_window'] for r in member_status),
                 'etfs_with_both_and_all_index_days': sum(r['fund_complete'] and r['index_all_days'] for r in member_status),
                 'known_index_changes_in_window': sorted(changed_indices),
                 'candidate_split_etfs': sum(r['candidate_split'] for r in member_status),
                 'fully_covered_mapped_groups_before_event_review': sum(
                     all(r['fund_complete'] and r['index_endpoints'] for r in group) for group in groups.values()),
                 'fully_covered_groups_without_known_index_change': sum(
                     all(r['fund_complete'] and r['index_endpoints'] and not r['index_change_in_window']
                         for r in group) for group in groups.values()),
                 'incomplete_reasons': dict(Counter(reason for r in member_status for reason, bad in
                                                    [('fund_shares_or_nav', not r['fund_complete']),
                                                     ('index_base_or_end', not r['index_endpoints'])] if bad))}
        output['windows'][str(n)] = stats
    output['limitations'] = [
        '仅检查当前官方映射的股票ETF，尚未核实历史映射生效期与未映射ETF是否属于同一指数。',
        '已标记但未核实的份额折算不得自动调整，统计值不是可发布资金流数量。',
        '指数收益只要求基期与期末点位；同时记录全窗口指数日点位完整数。',
    ]
    (ROOT / 'calculation-coverage.json').write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding='utf8')
    for n, stats in output['windows'].items():
        print(n, 'days', 'ETF both', stats['etfs_with_both'], '/', len(maps),
              'groups', stats['fully_covered_mapped_groups_before_event_review'], '/', stats['index_groups'])


if __name__ == '__main__':
    main()
