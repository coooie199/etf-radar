"""输出历史库的覆盖率和缺失明细，供阶段验收复核。"""
import json
import sqlite3
from build_universe import ROOT


def main():
    db = sqlite3.connect(ROOT / 'history.sqlite')
    counts = {}
    for table in ('shares', 'nav', 'idx'):
        counts[table + '_rows'] = db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
        counts[table + '_codes'] = db.execute(f'SELECT COUNT(DISTINCT code) FROM {table}').fetchone()[0]
        counts[table + '_dates'] = db.execute(f'SELECT COUNT(DISTINCT date) FROM {table}').fetchone()[0]
        counts[table + '_range'] = db.execute(f'SELECT MIN(date),MAX(date) FROM {table}').fetchone()
    missing = db.execute('''SELECT s.code,s.date,s.exchange FROM shares s
        LEFT JOIN nav n ON n.code=s.code AND n.date=s.date WHERE n.code IS NULL
        ORDER BY s.date,s.code''').fetchall()
    latest = db.execute('SELECT MAX(date) FROM shares').fetchone()[0]
    counts['share_nav_matched'] = db.execute('''SELECT COUNT(*) FROM shares s
        JOIN nav n ON n.code=s.code AND n.date=s.date''').fetchone()[0]
    counts['missing_nav_for_shares'] = len(missing)
    counts['missing_nav_etf_count'] = len(set(x[0] for x in missing))
    counts['latest_share_rows'] = db.execute('SELECT COUNT(*) FROM shares WHERE date=?', (latest,)).fetchone()[0]
    counts['latest_missing_nav_rows'] = sum(x[1] == latest for x in missing)
    counts['missing_nav_by_exchange'] = {ex: sum(x[2] == ex for x in missing) for ex in ('SSE', 'SZSE')}
    db.close()
    result = {'counts': counts, 'missing_nav_records': [dict(code=c, date=d, exchange=e) for c,d,e in missing]}
    (ROOT / 'history-coverage.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps(counts, ensure_ascii=False))


if __name__ == '__main__':
    main()
