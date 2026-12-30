"""Audit exact-date Shares/NAV matching and provenance after normalization."""
import json
import sqlite3
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parent

def read(name):
    return json.loads((ROOT/name).read_text(encoding='utf8'))

def main():
    db=sqlite3.connect(ROOT/'history.sqlite')
    q=read('history-quality.json')
    radar=read('rolling-radar-5d.json')
    etfs=read('rolling-etf-flows.json')
    daily=read('daily-nav-coverage.json')
    index=read('daily-index-coverage.json')
    latest=radar['snapshots'][-1]
    matched=q['counts']['matched_share_nav']
    shares=q['counts']['sse_shares']+q['counts']['szse_shares']
    missing=db.execute('''SELECT s.code,COUNT(*),MIN(s.date),MAX(s.date) FROM shares s
        LEFT JOIN nav n ON n.code=s.code AND n.date=s.date WHERE n.code IS NULL
        GROUP BY s.code ORDER BY COUNT(*) DESC,s.code''').fetchall()
    by_source=dict(db.execute("SELECT CASE WHEN source LIKE 'SSE_PCF_PRIOR_DAY_NAV|%' THEN 'SSE official NAV' ELSE 'Eastmoney NAV' END,COUNT(*) FROM nav GROUP BY 1"))
    day=latest['as_of']
    official_latest=db.execute("SELECT COUNT(*) FROM nav WHERE date=? AND source LIKE 'SSE_PCF_PRIOR_DAY_NAV|%'",(day,)).fetchone()[0]
    day_shares,day_match=db.execute('''SELECT COUNT(*),SUM(n.code IS NOT NULL) FROM shares s
        LEFT JOIN nav n ON n.code=s.code AND n.date=s.date WHERE s.date=?''',(day,)).fetchone()
    unmatched=[(code,date) for code,date in db.execute('''SELECT s.code,s.date FROM shares s
        LEFT JOIN nav n ON n.code=s.code AND n.date=s.date WHERE n.code IS NULL ORDER BY s.code,s.date''')]
    baseline_shares=380820+952
    baseline_match=380820
    prior_shares,new_match_prior=db.execute('''SELECT COUNT(*),SUM(n.code IS NOT NULL) FROM shares s
        LEFT JOIN nav n ON n.code=s.code AND n.date=s.date WHERE s.date<='2026-12-18' ''').fetchone()
    reasons=Counter('latest_date' if record_date==day else 'historical_source_gap'
                    for _,record_date in unmatched)
    lines=['# ETF 历史份额与单位净值数据审核', '',
        f'生成依据：本地归档至 **{day}**。同代码、同交易日匹配；份额取交易所，净值优先取上交所可核实的日终净值，缺口再取东方财富历史单位净值。', '',
        '## 匹配率', '',
        '| 阶段 | 交易所份额行 | 同日 NAV 匹配 | 缺 NAV | 匹配率 |',
        '|---|---:|---:|---:|---:|',
        f'| 原始审核（截至 12-18） | {baseline_shares:,} | {baseline_match:,} | 952 | {baseline_match/baseline_shares:.4%} |',
        f'| 历史补齐后（截至 12-18） | {prior_shares:,} | {new_match_prior:,} | {prior_shares-new_match_prior:,} | {new_match_prior/prior_shares:.4%} |',
        f'| 当前归档（含 {day}） | {shares:,} | {matched:,} | {shares-matched:,} | {matched/shares:.4%} |', '',
        f'- {day} 交易所份额 {day_shares:,} 条，同日 NAV {day_match:,} 条，缺失 {day_shares-day_match:,} 条。历史缺口从 952 降至 {prior_shares-new_match_prior}；新增交易日又带来 {day_shares-day_match} 条缺口。',
        f'- 去重后的净值来源：上交所官方 {by_source.get("SSE official NAV",0):,} 条；东方财富 {by_source.get("Eastmoney NAV",0):,} 条。原始候选数：上交所 {q["counts"].get("nav_sse_official_candidates",0):,}，东方财富 {q["counts"].get("nav_eastmoney_candidates",0):,}；跨源显著差异 {q["nav_conflict_count"]} 条。',
        f'- {day} 当前选用上交所官方 PCF 净值 {official_latest} 条。最近一轮东方财富查询 {daily["eastmoney_requested"]} 只，获得 {daily["eastmoney_ok"]} 只；该轮未获得 {len(daily["eastmoney_missing"])} 只。后续补查结果以当前数据库及逐条缺口为准。PCF 的 NAV 对应其 PRE_TRADING_DAY；日期校验不通过的记录不会入库。',
        '- 目前核实可自动获取的上交所官方 PCF 净值只覆盖当次披露的前一交易日；本轮未接通沪深交易所可公开批量回溯的一年日终单位净值接口。历史 NAV 仍主要依赖东方财富，不能称为“历史官方优先”已完成。深交所官方历史 NAV 也未接通。',
        '', '## 剩余缺口', '',
        f'- 仍缺 {len(unmatched)} 条，涉及 {len(missing)} 只 ETF。逐条清单见 `nav-missing-records.json`。缺失原因仅按可核查事实标注：{reasons["historical_source_gap"]} 条为历史来源未给出同日单位净值，{reasons["latest_date"]} 条在最新日未给出；不能据此推断基金未成立或停牌。',
        '| ETF | 缺失条数 | 最早日期 | 最晚日期 |', '|---|---:|---|---|']
    lines += [f'| {code} | {n} | {first} | {last} |' for code,n,first,last in missing]
    lines += ['', '## 资金流与四象限', '',
        f'- 已重算逐只 ETF 五日资金流：{etfs["snapshots"][-1]["as_of"]} 可计算 {len(etfs["snapshots"][-1]["rows"])} 条。指数四象限当日完整 {latest["complete_groups"]}/{len(latest["groups"])} 组。ETF 资金流图无需指数行情，能显示已获取的 ETF 申赎。',
        f'- 指数当日中证本轮请求 {index["csi_requested"]} 个，新增 {index["csi_added"]} 个；国证本轮请求 {index["cni_requested"]} 个，新增 {index["cni_added"]} 个。中证当日仍缺 {index.get("csi_missing_after","待核")} 个收盘点位，{len(index.get("csi_deferred_rate_limit_codes",[]))} 个请求因连续 403 暂缓。因此最新四象限数量下降，不能误称为 ETF 净值缺失。',
        '- 已核实拆分按公告倍数调整份额；未核实异常、缺份额或缺净值的 ETF 不输出流入金额。这个检查不能保证历史所有拆分、指数变更或每日 07:30 准点生产要求。',
        '', '## 数据文件', '',
        '`history.sqlite` 保存原始交易所份额单位、来源和选中的净值，`nav_candidates` 表保留来源候选；`industry-raw`、`official-nav/sse`、`fund-history` 保存上游记录；`rolling-etf-flows.json` 和 `rolling-radar-5d.json` 为计算结果。', '']
    (ROOT/'nav-missing-records.json').write_text(json.dumps([{'code':c,'date':d,'reason':'source_missing_exact_date'} for c,d in unmatched],ensure_ascii=False,indent=2),encoding='utf8')
    (ROOT.parent/'reports'/'NAV_DATA_AUDIT_REPORT.md').write_text('\n'.join(lines),encoding='utf8')
    print(json.dumps({'matched':matched,'shares':shares,'missing':len(unmatched),'latest_etf_rows':len(etfs['snapshots'][-1]['rows'])},ensure_ascii=False))
    db.close()

if __name__=='__main__':main()
