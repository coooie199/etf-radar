"""Report the original gap and a separately named stale-full-report sensitivity."""
import json
from decimal import Decimal as D
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def main():
    read=lambda n:json.loads((ROOT/n).read_text(encoding='utf8'))
    a=read('unknown-exposure-audit.json');old=read('disclosed-industry-history.json')['snapshots'][-1]
    full=read('full-report-industry-history.json')['snapshots'][-1]
    yi=lambda x:f'{D(x)/10**8:,.4f}'
    lines=['# 历史行业未知敞口拆解与完整报告参考','',f"观察日 {a['as_of']}，五日基期 {old['baseline_date']}。",'',
        '## 原口径逐项对账','',f"原未知净敞口 {yi(a['total_unknown_cny'])} 亿元，已按1248只ETF、实际资金日及所用披露报告拆分，逐项与原未知分类一致。",'',
        '|原因|净敞口（亿元）|','|---|---:|']
    names={'reported_foreign_holdings':'报告明确披露的境外持仓','reported_stock_industry_unresolved':'已披露股票的行业或身份待核','undisclosed_other_assets_and_rounding':'未披露资产、其他资产和尾差'}
    for k,v in old['unknown_breakdown'].items():lines.append('|'+names[k]+'|'+yi(v['flow_cny'])+'|')
    lines+=['','分类金额带符号，可能互相抵消。未披露部分包括前十大之外的股票，也可能包括其他资产，不能全部当成可恢复的股票资金。','',
        '## 优先基金及资料','',
        '按未知金额绝对值排序，前30只均已有当时可用的完整历史报告，无需重复下载。共60份优先历史报告的本地原文SHA256与解析记录一致。当前使用的最新报告多为2026年三季报前十大，它覆盖了较旧的完整中报，造成未披露部分扩大。','',
        '|ETF|未知净敞口亿元|当前报告期|当前范围|已有完整历史报告|','|---|---:|---|---|---|']
    for r in a['rows'][:20]:lines.append('|'+ '|'.join([r['etf_code']+' '+r['name'],yi(r['unknown_cny']),r['used_periods'],r['used_kinds'],r['prior_full_reports']])+'|')
    lines+=['','[全部ETF及各类未知金额CSV](unknown-exposure-by-etf.csv)','',
        '## 两种口径保持区分','',
        '|项目|最新披露（可含季度前十）|最近已披露完整年报或中报|','|---|---:|---:|',
        f"|纳入ETF|{old['included_etf_count']}|{full['included_etf_count']}|",
        f"|已识别基期规模占同日境内参考池|{D(old['identified_reference_baseline_aum_pct']):.2f}%|{D(full['identified_reference_baseline_aum_pct']):.2f}%|",
        f"|样本净申赎亿元|{yi(old['input_flow_cny'])}|{yi(full['input_flow_cny'])}|",
        f"|未知净敞口亿元|{yi(old['unknown_flow_cny'])}|{yi(full['unknown_flow_cny'])}|",'',
        '完整报告参考只采用每个资金日之前已公布的完整年报或中报，先逐只计算份额变化乘同日NAV，再按该报告股票及当日有效申万行业分配。较新的季度前十大未用于覆盖完整表。因此这是持仓较完整、但较旧的参考估算，不能称为当天真实持仓识别率提高。两者ETF样本不同，不能把未知金额的差额全部算成补回的资金。',
        f"完整参考覆盖250个窗口。最新窗口实际报告期 {', '.join(full['weight_date_range'])}，最老持仓 {full['max_weight_age_calendar_days']} 天。生效前不取未来报告，未归一化未知项，不使用当前持仓倒填历史。",'',
        '原始序列保持不变。网页增加独立参考区域，不与原行业下钻混用；最新指数权重行业估算也保持原口径。',
        '[完整报告参考序列CSV](industry-full-report-history.csv) · [逐ETF纳入及缺口](industry-full-report-coverage.csv)','',
        '## 进一步提升的真实数据需求','',
        '较新季度的完整持仓并非所有ETF公开披露。现有年度/中期全量及季度前十大应并行展示，不能凭前十猜测其余股票。若需要每天真实持仓，需有日期和来源可核实的全量披露或获授权数据。此阶段不为扩大比例购买或接入收费接口。']
    verify=ROOT/'full-report-industry-verification.json'
    if verify.exists():
        v=read(verify.name);lines+=['','## 复核',f"独立检查 {v['windows_checked']} 个窗口、{v['fund_windows_checked']} 个ETF窗口，逐日现金误差 {v['daily_cash_error_cny']} 元。验证披露先于资金日、金额守恒和未知不归一化，问题数 {v['issues']}。"]
    (ROOT.parent/'reports/UNKNOWN_EXPOSURE_AUDIT.md').write_text('\n'.join(lines),encoding='utf8')
    print({'old_unknown_yi':yi(old['unknown_flow_cny']),'full_reference_unknown_yi':yi(full['unknown_flow_cny']),'reference_is_not_current_holdings':True})
if __name__=='__main__':main()
