"""Write a self-contained data gap and precision report from generated evidence."""
import json
import sqlite3
import statistics
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parent


def read(name):
    return json.loads((ROOT/name).read_text(encoding='utf8'))


def main():
    radar=read('rolling-radar-5d.json')
    gaps=read('radar-data-gaps-2026-12-18.json')
    precision=read('rolling-latest-precision-audit.json')
    quality=read('history-quality.json')['counts']
    history=read('history-coverage.json')['counts']
    cni_history=read('cni-history-coverage.json')['results']
    latest=radar['snapshots'][-1]
    groups=latest['groups']
    complete=[g for g in groups if g['complete']]
    quadrant=Counter(('R' if g['index_return_pct']>=0 else 'L')+('U' if g['flow_ratio_pct']>=0 else 'D') for g in complete)
    missing_index=[g for g in gaps['incomplete_groups'] if 'index_endpoint_missing' in g['reasons']]
    missing_funds=[(g,d) for g in gaps['incomplete_groups'] for d in g['missing_details']]
    changes=[g for g in gaps['incomplete_groups'] if 'known_index_change' in g['reasons']]
    db=sqlite3.connect(ROOT/'history.sqlite')
    first_shares={code:db.execute('SELECT min(date) FROM shares WHERE code=?',(code,)).fetchone()[0]
                  for group in gaps['deferred_new_members'] for code in group['etf_codes']}
    db.close()
    csi_funds={r['code']:r for r in read('official-mappings.json')['records']}
    class_counts=Counter(g['index_class'] for g in complete)
    expected=sum(g['member_count'] for g in groups)
    included=sum(g['member_count'] for g in complete)
    one_year=[s['complete_groups'] for s in radar['snapshots']]
    lines=[
        '# ETF 雷达数据完整性与四象限试算审核',
        '',
        '审核数据截止：**2026-12-18**；五日基期：**2026-12-11**，计算日：**2026-12-14 至 12-18**。此文件根据本地结果自动生成，所有“完整”均限于已映射成员，未达到全市场或 31 行业生产验收。',
        '',
        '## 数据覆盖与更新时效',
        '',
        f'- 已归档 {quality["share_dates"]} 个份额交易日；份额 {quality["sse_shares"]+quality["szse_shares"]:,} 条，单位净值 {quality["nav"]:,} 条，同代码同日匹配 {quality["matched_share_nav"]:,} 条，份额有记录而同日净值缺失 {quality["missing_nav_for_shares"]:,} 条。缺失没有填零。',
        f'- 中证指数本地历史 {history["idx_codes"]} 个、{history["idx_rows"]:,} 条点位；国证已复核候选对应的 {len(cni_history)} 个指数另有 {sum(r["rows"] for r in cni_history):,} 条点位。两类指数行情均按原提供方收盘点位计算，未用 ETF 市价替代。',
        f'- 五日滚动结果共有 {len(radar["snapshots"])} 个观察日，范围 {radar["snapshots"][0]["as_of"]} 至 {latest["as_of"]}；每日可计算组数最少 {min(one_year)}、最多 {max(one_year)}、平均 {statistics.mean(one_year):.1f}。这不代表每组全年连续有效。',
        f'- 最新日已知股票 ETF 映射成员 1,385 只（中证 1,154、国证已复核候选 231；两只新上市暂缓）；本次基期可进入计算的成员 {expected:,} 只，另有 5 只份额首次出现于基期之后，暂缓本窗口。其中 {included:,} 只属于输入完整且不跨已知变更的指数组。另有 252 只被动股票相关 ETF 待其他提供方映射、18 只主动股票 ETF 无跟踪指数。',
        '- **当前结果不是最新交易日**：本地截至 12-18；上交所 12-21 的 ETF 份额接口已返回 948 条日期一致记录，证据见 `audit-evidence/sse-2026-12-21-availability.json`。12-21 的沪深份额、净值和指数点位尚未一起完成本项目回填，不能把 12-18 结果称为实时更新。',
        '',
        '## 最新五日四象限',
        '',
        f'- 可绘制 {len(complete)} / {len(groups)} 组：中证 {sum(g["complete"] and g["index_provider"]=="CSI" for g in groups)} 组，国证 {sum(g["complete"] and g["index_provider"]=="CNI" for g in groups)} 组。右上趋势确认 {quadrant["RU"]}、左上逆势加仓 {quadrant["LU"]}、右下获利了结 {quadrant["RD"]}、左下趋势瓦解 {quadrant["LD"]}。',
        f'- 已绘制组按原指数类别统计：中证 Sector {class_counts["Sector"]}、Thematic {class_counts["Thematic"]}、Strategy {class_counts["Strategy"]}、Size {class_counts["Size"]}、其他中证 {sum(v for k,v in class_counts.items() if k not in ("Sector","Thematic","Strategy","Size","CNI"))}、国证待行业归类 {class_counts["CNI"]}。不能把 Sector 或国证候选直接称为 31 个申万行业。',
        '- 横轴 = 指数期末收盘 / 基期收盘 − 1；纵轴 = 五日逐只 ETF 净申赎金额合计 / 基期逐只 ETF 规模合计；气泡半径按期末规模平方根缩放。颜色仅表示净流入符号，不做资金来源归因。',
        '',
        '## 哪些 ETF / 指数无法计算完整气泡',
        '',
        f'- {len(gaps["incomplete_groups"])} 组未达完整条件。原因会重叠：{len(missing_index)} 个指数没有本地基期或期末点位（实查均没有该指数一年历史点位），涉及 {len({c for g in missing_index for c in g["member_codes"]})} 只当前映射 ETF；{len({g["index_code"] for g,d in missing_funds})} 组有成员份额或净值缺口；{len(changes)} 组跨已知指数变更。本次 5 只新基金因基期尚无交易所份额，单独暂缓加入，不阻断同指数老基金计算。',
        '- 此外，252 只被动股票相关 ETF 尚无本项目可执行的正式指数映射，不进入任何完整气泡；逐只代码见 `radar-data-gaps-2026-12-18.json` 的 `unmapped_passive_codes`。主动 18 只和暂缓的 158060、158091 不进入指数四象限。',
        '',
        '### 本窗口暂缓的新成员',
        '',
        '| 指数 | ETF | 基金成立日 | 交易所份额首次日期 |',
        '|---|---|---|---|',
    ]
    for group in gaps['deferred_new_members']:
        for code in group['etf_codes']:
            lines.append(f'| {group["index_code"]} | {code} | {csi_funds[code]["product"]["inceptionDate"]} | {first_shares[code]} |')
    lines.extend(['','这些基金本窗口尚无可比基期份额；下一窗口若连续六日资料齐全，可自动加入。另两只国证新基金 158060、158091 按当前审核范围暂缓。'])
    lines.extend(['','### 真正缺份额 / 净值的已入组成员','','| 指数 | ETF | 缺份额日期 | 缺净值日期 |','|---|---|---|---|'])
    for group,detail in missing_funds:
        lines.append(f'| {group["index_code"]} | {detail["etf_code"]} | {", ".join(detail["share_dates"]) or "—"} | {", ".join(detail["nav_dates"]) or "—"} |')
    if not missing_funds:lines.append('| — | — | 本次无 | 本次无 |')
    lines.extend(['','### 指数行情完全缺失（54 个）','','| 指数代码 | 指数名称 | 当前映射 ETF 数 | ETF 代码 |','|---|---|---:|---|'])
    for g in missing_index:
        lines.append(f'| {g["index_code"]} | {g["index_name"]} | {len(g["member_codes"])} | {", ".join(g["member_codes"])} |')
    lines.extend(['','### 跨已知指数变更的指数组','','| 指数代码 | 来源 | 当前映射 ETF 数 | 叠加指数行情缺失 |','|---|---|---:|---|'])
    for g in changes:
        lines.append(f'| {g["index_code"]} | {g["provider"]} | {len(g["member_codes"])} | {"是" if "index_endpoint_missing" in g["reasons"] else "否"} |')
    lines.extend([
        '',
        '## 试算精确度与边界',
        '',
        f'- 对网页实际绘制的全部 {precision["verified_groups"]} 组，另从 SQLite 份额与净值、公告折算倍数和指数原始点位独立复算；净额、基期规模、期末规模的 JSON 数值与 Decimal 精确结果差额上限均为 **0 元**；流入率最大序列化差 {precision["max_serialization_error"]["flow_ratio_pct"]} 个百分点，指数收益最大差 {precision["max_serialization_error"]["index_return_pct"]} 个百分点；超出 0.01 元或 10⁻⁸ 个百分点的组为 **{len(precision["issues"])}**。',
        '- 国证候选池另外固定种子随机抽 10 个组，逐只、逐日复算金额及收益均精确一致，见 `cni-trial-verification.json`。这些复算验证**算术**，不验证第三方净值真伪、ETF 全市场同指数成员或历史映射逐日有效性。',
        '- 当前单位净值来自东方财富而非已逐只与基金管理人原始公告核对；中证缺失的 54 个当前指数组没有本地行情，不能用 ETF 市价替代。31 行业分类、其他 252 只映射和连续十个交易日 07:30 前更新均未完成。',
        '',
        '复核文件：`rolling-radar-5d.json`、`radar-data-gaps-2026-12-18.json`、`rolling-latest-precision-audit.json`、`cni-reviewed-candidates.json`、`cni-index-regime-events.json`。',
        '',
    ])
    path=ROOT.parent/'reports'/'RADAR_COMPLETENESS_REPORT.md'
    path.write_text('\n'.join(lines),encoding='utf8')
    print(path.name,len(lines),'lines')


if __name__=='__main__':main()
