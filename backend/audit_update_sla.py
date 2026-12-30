"""Measure the ten-trading-day 07:30 Beijing update gate from recorded runs."""
import json
import sqlite3
from collections import defaultdict
from pathlib import Path

ROOT=Path(__file__).resolve().parent

def main():
    db=sqlite3.connect(ROOT/'history.sqlite')
    dates=[r[0] for r in db.execute('SELECT DISTINCT date FROM shares ORDER BY date DESC LIMIT 10')]
    db.close()
    path=ROOT/'daily-update-history.jsonl'
    runs=defaultdict(list)
    if path.exists():
        for line in path.read_text(encoding='utf8').splitlines():
            if not line.strip():continue
            row=json.loads(line)
            if row.get('as_of'):runs[row['as_of']].append(row)
    rows=[]
    for day in dates:
        attempts=runs.get(day,[])
        accepted=[r for r in attempts if r.get('production_sla_met')]
        last=attempts[-1] if attempts else {}
        rows.append({'trading_day':day,'attempts':len(attempts),
                     'passed':bool(accepted),'last_result':last.get('result'),
                     'last_finished_beijing':last.get('finished_at_beijing')})
    passed=sum(r['passed'] for r in rows)
    summary={'latest_ten_trading_days':list(reversed(rows)),'passed_days':passed,
             'requirement_met':len(rows)==10 and passed==10,
             'note':'A pass requires a recorded complete update before 07:30 Beijing. Partial data, missing runs and later completions fail.'}
    (ROOT/'update-sla-audit.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8')
    lines=['# 每日 07:30 更新验收','',
           f'最近十个已归档份额交易日：**{passed}/{len(rows)}** 日满足“完整更新且北京时间 07:30 前完成”；生产验收：**{"通过" if summary["requirement_met"] else "未通过"}**。',
           '', '| 交易日 | 运行次数 | 达标 | 最近一次状态 | 最近完成时间（北京时间） |',
           '|---|---:|---|---|---|']
    for r in reversed(rows):
        lines.append(f'| {r["trading_day"]} | {r["attempts"]} | {"是" if r["passed"] else "否"} | {r["last_result"] or "未记录"} | {r["last_finished_beijing"] or "—"} |')
    lines += ['', '判定只使用保存在 `daily-update-history.jsonl` 的实际运行记录；早于记录系统建立的日期视为未验证。数据源缺失时即使脚本运行成功，也按部分更新处理。','']
    (ROOT.parent/'reports'/'UPDATE_SLA_REPORT.md').write_text('\n'.join(lines),encoding='utf8')
    print(json.dumps({'passed':passed,'days':len(rows),'requirement_met':summary['requirement_met']},ensure_ascii=False))

if __name__=='__main__':main()
