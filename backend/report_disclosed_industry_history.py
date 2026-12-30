"""Report the scope and limitations of the separately disclosed-holdings proxy."""
import csv,json
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def main():
    read=lambda n:json.loads((ROOT/n).read_text(encoding='utf8'))
    data=read('disclosed-industry-history.json');history=read('historical-report-industry.json');pending=read('remaining-mapping-audit.json')['records']
    lines=['# 一年31行业：历史披露持仓参考估算','',
      '严格每日实际权重仍未补齐；本文件和网页新曲线是单独的历史披露持仓参考估算，不替换严格口径，也不把未通过的严格状态改写为已完成。',
      '', '## 本轮实际补采与计算','',
      f'已解析{len(history["holdings_records"])}份报告（此前138份），补入观察期之前的2025年半年报、三季报作为历史证据；共{sum(len(r["constituents"]) for r in history["holdings_records"])}条股票持仓行。',
      f'有效持仓样本{len(data["candidate_etf_codes"])}只ETF，在{sum(s["included_etf_count"]>0 for s in data["snapshots"])}/{len(data["snapshots"])}个五日观察窗口有部分样本结果。首窗{data["snapshots"][0]["included_etf_count"]}只，末窗{data["snapshots"][-1]["included_etf_count"]}只。不是全市场覆盖。',
      '部分候选的缓存公告目录没有目标历史报告，详见采集计划；未以名称、现有权重或其他基金报告代替。',
      '', '## 标准方法与项目估算的边界','',
      '[CFRA ETF资金流方法](https://www.cfraresearch.com/blog/analyzing-etf-flow-trends-for-trading-investment-analysis/)明确采用当日份额变化乘当日日终NAV，并调整拆分／合并；[MathWorks会议资料](https://www.mathworks.com/content/dam/mathworks/mathworks-dot-com/company/events/conferences/matlab-computational-finance-conference-nyc/2014/proceedings/statistical-analysis-of-etf-flows.pdf)同样把逐日申赎加总成窗口流量。保留项目原有同日净值规则，不混用二级市场成交额。',
      '行业敞口不是法定统一的资金转移统计。这里将每日ETF申赎按历史披露的净资产持仓权重拆分，是项目代理估算，不称为行业股票实际买卖额；Brinson收益归因也不能替代申赎计算。',
      '', '```text',
      'ETF日申赎 = (当日份额 - 前日份额 × 当日已核实折算因子) × 当日单位净值',
      '行业日敞口 = Σ ETF日申赎 × 该日可使用的历史披露行业权重',
      '行业五日敞口 = Σ 五个申赎日的行业日敞口',
      '行业基期规模敞口 = Σ 基期ETF规模 × 基期可使用的历史披露行业权重',
      '行业五日敞口率 = 行业五日敞口 ÷ 行业基期规模敞口',
      '```','',
      '每个资金日、基期分别选择经济日不晚于该日且披露日期严格早于该日的最近一期历史报告。只知道日期时，从披露后的下一日才允许使用；不把2026年的报告倒填至2025年。一个五日窗口可使用不同历史报告，不能用窗口末日权重一次性分摊。',
      '这是持仓权重冻结代理，不是按价格漂移还原后的实际日权重。披露日只是现存材料所载日期，未完整核定历史修订可见性；份额和NAV是同日经济口径事后数据，未证明当时已披露，不可用于宣称无前视偏差的历史策略回测。',
      '股票行业使用申万历史有效区间联查。季报只披露前十大，不归一化；剩余股票、非股票资产及不能识别的行业全部单列未知。缺份额、同日NAV、基期报告或存在未核实折算的基金窗口剔除并记录原因，不填零。',
      '现金分红单独看，不作为份额申赎扣减。金额守恒仅证明拆分计算自洽，不证明滞后权重等于当日真实持仓。','',
      '## 逐观察日覆盖','',
      '| 日期 | 样本ETF | 已识别基期规模权重 | 最老持仓距资金日（自然日） | 未知敞口（元） |',
      '|---|---:|---:|---:|---:|']
    for s in data['snapshots']:
        lines.append(f'| {s["as_of"]} | {s["included_etf_count"]} | {s["identified_baseline_weight_pct"]} | {s["max_weight_age_calendar_days"]} | {s["unknown_flow_cny"]} |')
    lines+=['','## 64只待核实ETF的本轮优先级','',
      '按现有基金类型盘点；仅代表本轮31行业任务的范围安排，原记录、净值、份额与证据全部保留，不以不重要为由删除。未匹配不代表必须付费，也不代表停牌。','',
      '| 基金类型 | 数量 | 31行业任务安排 |','|---|---:|---|']
    for kind,n in Counter(r['fund_type'] for r in pending).items():
        scope='单列，不强行计入A股申万31行业' if any(t in kind for t in ('商品','固收','海外')) else '优先核实实际投资市场；有历史持仓可直接穿透，不必先猜指数代码'
        lines.append(f'| {kind} | {n} | {scope} |')
    lines+=['','## 严格历史仍需补齐','',
      '一年逐日完整指数成分权重（或相同经济日的ETF真实完整持仓）、历史跟踪关系有效期、原始发布时间及修订记录。已知历史股票行业区间不能替代这些数据。',
      '本轮FTShare旧路由返回迁移提示后，已从公开gateway取得真实历史权重快照，见ARCHIVED_WEIGHT_COVERAGE.md；仍非逐日完整，也缺原始发布时间。另一GitHub月度归档示例只有Symbol和Name，不含权重，拒绝入权重表。CIIS官方产品说明明确区分当日收盘和次日开盘权重，但本机未取得授权文件。ZhunData文档声称有日度权重，尚未验证全量覆盖和来源，不能当作已取到的数据。',
      '[逐日CSV](industry-disclosed-history.csv)；[来源与费用](SOURCE_ACCESS_COST_AUDIT.md)。逐只逐日追溯保存在backend/disclosed-industry-trace.json，严格就绪状态仍由DAILY_INDUSTRY_READINESS.md单独报告。','']
    verify=ROOT/'disclosed-industry-verification.json'
    if verify.exists():
        v=read(verify.name)
        lines+=['## 本轮独立验证','',f'独立复算{v["windows_checked"]}个观察窗口、{v["fund_windows_checked"]}个基金窗口，逐日金额对照原始SQLite的最大差额{v["daily_cash_error_cny"]}元；逐资金日核对披露日期早于使用日期，未知项未归一化。该结果仅证明公式、选择规则和金额守恒，不证明权重实时准确或历史数据无修订。','']
    (ROOT.parent/'reports/DISCLOSED_INDUSTRY_HISTORY.md').write_text('\n'.join(lines),encoding='utf8')
    print({'report':'DISCLOSED_INDUSTRY_HISTORY.md','sample_windows':len(data['snapshots'])})
if __name__=='__main__':main()
