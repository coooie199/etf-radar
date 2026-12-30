"""Current two-view product audit, with explicit source/scope/coverage limits."""
import csv,json
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def main():
    read=lambda name:json.loads((ROOT/name).read_text(encoding='utf-8-sig'))
    data=read('disclosed-industry-history.json');reports=read('historical-report-industry.json');radar=read('rolling-radar-5d.json')
    usable=[s for s in data['snapshots'] if s['included_etf_count']];first,last=usable[0],usable[-1]
    archive=read('archive-weight-coverage.json');prices=read('sw-industry-price-history.json');plan=read('historical-holdings/report-plan.json')
    ledger=read('etf-index-sector-ledger.json');enhanced={r['etf_code'] for r in ledger['records'] if r['relation_type']=='enhanced_benchmark'}
    parsed_codes={r['etf_code'] for r in reports['holdings_records']}
    excluded=[r for r in reports['errors'] if r['error'].startswith('non_mainland_')]
    quarantine=[r for r in reports['errors'] if not r['error'].startswith('non_mainland_')]
    rows=[]
    for r in reports['errors']:
        rows.append({**r,'category':'outside_SW31_foreign_holdings' if r in excluded else 'parse_or_validation_pending',
                     'source':'https://pdf.dfcfw.com/pdf/H2_'+r['document_id']+'_1.pdf'})
    if rows:
        with (ROOT.parent/'reports/industry-report-exclusions.csv').open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    lines=['# 两个核心视角：一年行业覆盖扩展审核','',
      f'观察区间{data["snapshots"][0]["as_of"]}至{data["snapshots"][-1]["as_of"]}。本轮按独立交易日历修正为{len(data["snapshots"])}个五日观察窗口，不能再用缺记录后的最近五条份额拼接。',
      '', '## 视角A：跟踪指数四象限','',
      '- 每个气泡一个真实跟踪指数；逐只ETF先计算拆分调整份额变化×同日单位NAV，再按指数汇总。纵轴为五日净申赎合计÷同一成员样本基期规模，气泡面积正比同一成员样本期末规模；横轴为指数端点收益，不以ETF价格代替。',
      f'- 当前计算池{len(radar["snapshots"][-1]["groups"])}个指数组。成员数量、已算数量、缺口与逐只ETF明细继续展示；{len(enhanced)}只增强型ETF的基准不作为被动真实跟踪关系，逐只ETF及真实持仓穿透仍可单列。',
      '- 颜色表示主题类别或有真实历史日期支持的最大行业敞口，后者只是描述，不是单行业归属门槛。无历史证据用灰色，不拿当前行业权重涂过去一年。行业筛选按历史敞口权重，不设60%门槛。',
      '- 成员历史有效期仍未完全审定；当前关系、已知变更阻断和历史核验状态需分开理解，四象限存在不代表历史映射审核已全部通过。',
      '', '## 视角B：31行业资金变化','',
      '主表显示对应申万一级行业价格指数的五日涨跌、五日ETF申赎行业敞口、敞口率、ETF数和起止日期。资金和行业价格分别计算，缺行情不阻断资金拆分；价格指数为人民币价格收益，不与全收益或跨境本币收益混用。',
      f'- 报告采集候选从37只扩大到{len(plan["target_codes"])}只；计划{len(plan["records"])}份报告，采集目录／下载异常{len(plan["errors"])}项。',
      f'- 实际接受{len(reports["holdings_records"])}份报告、{len(parsed_codes)}只ETF、{sum(len(r["constituents"]) for r in reports["holdings_records"])}条股票行；{len(excluded)}份为境外持仓专表，不进入申万31行业，不属于解析失败；另{len(quarantine)}份仍待格式／质量核验。',
      f'- {len(usable)}/{len(data["snapshots"])}个观察日有样本结果。首窗{first["as_of"]}纳入{first["included_etf_count"]}只，最近可算窗{last["as_of"]}纳入{last["included_etf_count"]}只；此前为32—36只。',
      f'- 最近可算窗：样本基期规模覆盖参考池{float(last["sample_baseline_aum_coverage_pct"]):.2f}%；样本内部已识别行业权重{float(last["identified_baseline_weight_pct"]):.2f}%；对应参考池实际已识别行业规模约{float(last["identified_reference_baseline_aum_pct"]):.2f}%。三个比例不是一回事，不能把样本规模覆盖误称行业穿透完整率。',
      f'- 参考池为现有境内分类中该窗口输入完整的{last["reference_complete_domestic_etf_count"]}只ETF；分类存在待复核，不能视为已审定的历史全市场名录。采集已扩大到现有境内候选并保留旧样本证据；当前分类的检索范围仍有存续／选择偏差，不能声称历史全量。',
      f'- 已取得{len(prices["records"])}个申万一级行业的官方行情、{sum(len(r["prices"]) for r in prices["records"])}条日期记录；缺少端点的行业收益保留空值。',
      '', '## 历史计算口径','',
      '```text',
      'ETF日净申赎 = (S_t - S_(t-1) × 已核实折算因子) × NAV_t',
      '行业五日敞口 = Σ资金日 ΣETF (ETF日净申赎 × 当日可使用的历史披露行业权重)',
      '行业敞口率 = 行业五日敞口 ÷ 同一成员样本基期规模敞口',
      '```','',
      '先按原始基金报告的经济日、披露日选择该资金日之前已披露的历史报告，再以股票身份和申万有效区间穿透。一个窗口可以跨报告切换，不能只拿末日权重乘五日金额。没有指数映射的ETF也可凭实际历史持仓穿透；每只基金每个资金日只计一次，不因同属多个主题或行业重复计全额。',
      '权重在历史报告之间冻结，未调整价格漂移及调仓，这是可复核的滞后持仓代理。前十大以外、股票身份不明及非股票资产单列未知，不放大至100%；现金分红不机械作为申赎扣减。份额、NAV仍是事后修订口径，未完整证明原始披露可见性，不能称每日真实权重或无前视偏差回测。',
      '部分PDF市场价值跨行不能完整还原，但最后一列净资产权重、股票代码和行数可以独立验证：只使用明确披露的权重，市场价值保留NULL并标记，绝不编造金额。它不参与申赎公式；权重列本身不清楚的报告继续隔离。',
      '', '## 交易日窗口修正及末日缺口','',
      '独立交易日历来自新浪交易日历，经AKShare解码；与申万官方交易日期交叉检查。原份额日期集合漏掉2026-12-23，旧2026-12-24窗口实际跨六个交易日；现固定为12-17基期、12-18/21/22/23/24五日。近期补采按每个真实交易日逐一取份额和同日NAV，具体恢复结果见本轮扩展审核；以后有缺口仍不能跳日或填零。',
      '网页默认最近有完整指数输入的观察日，仍保留更晚日期可查看缺口。不是将旧日期伪装为最新数据。此修正增加一个观察日，旧报告的246窗口是上轮快照，不与新247窗口直接混比。',
      '', '## 历史权重续采','',
      f'当前归档{archive["index_count"]}个指数、{archive["snapshot_count"]}份快照，仍主要是月末／调样日；未以当前权重倒填。请求接口错误{archive["source_errors"]}项，另有{archive["requested_index_count"]-archive["index_count"]}个请求未取得合格窗口内快照；两类缺口分开。',
      '续采脚本backend/resume_archived_weights.py已就绪；一次性Windows任务注册未获执行权限，尚未创建，不能保证到期自动运行。现有每日更新流程运行时会检查冷却时间并续采。',
      '', '## 独立复核','']
    for name in ('disclosed-industry-verification.json','historical-report-industry-verification.json','archive-weight-verification.json','two-view-verification.json'):
        path=ROOT/name
        if path.exists():lines.append('- '+name+'：`'+json.dumps(read(name),ensure_ascii=False)+'`')
    lines+=['','真实无头Chrome已检查两个视角顺序、映射搜索／筛选、行业切换、31行主表、行业收益列、历史曲线及归档表；主图与行业组件截图保存在browser-check/。行业组件截图单独隐藏其他区块以避免长页面滚动截图干扰。','', '## 审核文件','',
      '[逐ETF逐窗口纳入及缺失原因CSV](industry-etf-window-coverage.csv)；[31行业历史结果CSV](industry-disclosed-history.csv)；[逐报告排除／隔离CSV](industry-report-exclusions.csv)。',
      '[历史归档权重覆盖](ARCHIVED_WEIGHT_COVERAGE.md)；[跨境口径](CROSSBORDER_CALCULATION_BOUNDARIES.md)；[严格PIT就绪](DAILY_INDUSTRY_READINESS.md)。严格PIT状态未因样本扩大而改写为通过。','']
    (ROOT.parent/'reports/TWO_VIEW_COVERAGE_AUDIT.md').write_text('\n'.join(lines),encoding='utf8')
    print({'report':'TWO_VIEW_COVERAGE_AUDIT.md','usable_windows':len(usable),'first':first['included_etf_count'],'latest_usable':last['included_etf_count'],'parsed_funds':len(parsed_codes),'quarantined_reports':len(quarantine)})
if __name__=='__main__':main()
