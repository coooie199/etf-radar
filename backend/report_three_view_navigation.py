"""Refresh scope/navigation documentation from the current calculation audit."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def main():
    read=lambda n:json.loads((ROOT/n).read_text(encoding='utf8'))
    verify=read('industry-drilldown-verification.json');primary=read('disclosed-industry-history.json');last=primary['snapshots'][-1]
    text=f'''# 三个视角、路径摘要与下钻审核

当前观察日：{last['as_of']}；行业样本{last['included_etf_count']}/{last['candidate_etf_count']}只采集候选。默认行业页，行业、指数、单只ETF共用观察日，可独立切换，也可逐层下钻。

## 本轮界面

- 桌面路径摘要固定在可视区域顶部，显示行业名称；进一步选中指数时显示“行业 / 指数”，不再只显示笼统的贡献分解。
- 明确列出相关已关联指数数量、行业ETF去重数、当前路径ETF数量，以及关系待核ETF数量；同一ETF跨行业的数量不可相加。
- 显示当前路径的五日行业敞口、基期敞口净流入率及该行业价格五日涨跌；指数和单ETF独立视角则标为整体申赎，避免把不同金额范围混为一谈。
- 快捷行业选择保留当前视角并清除下一级指数路径；“返回行业”保留所选行业，“清除下钻路径”恢复当前视角全池。日期变化同步刷新名称、成员、金额和缺口。
- 下钻分解表标题同时显示行业、所选指数和ETF数；没有穿透记录显示缺失，不显示零申赎。映射核验表及公告检查保留在核心图表下方。

## 数据分组

ETF—行业边来自逐资金日的历史披露持仓，先计算拆分调整份额变化×同日NAV，再按历史报告权重拆分；不是按ETF简称归行业，不拿当前权重倒填。

行业下钻按当日计算组中的唯一ETF成员关系匹配指数，兼容已确认的跟踪指数变更有效期。当前关系仍须核实，增强基准、冲突、已知跨变更窗口或无可用关系均单列，不把同一ETF全额放入多个指数。未审定的历史关系不会因界面新增摘要而自动变成已核实。

指数组各贡献之和对回行业主表；ETF贡献之和对回所选指数组。行业敞口、指数整体申赎、ETF整体申赎不能相加。

## 复核

独立检查{verify['windows']}个观察日、{verify['unique_fund_windows']}个唯一基金窗口、{verify['sector_edges']}条行业边；最大金额／基期规模对账差{verify['max_reconciliation_error_cny']}元。无重复基金窗口，未用当前权重回填。

真实Chrome交互结果见`browser-check/interaction-verification.json`；新增核对行业名称、ETF数、精确金额、快捷切换、返回行业及公告检查入口。缺失分支只在隔离测试页使用临时夹具并恢复，不改变交付数据。严格逐日真实权重与原始修订可见性尚未完整。

[每日公告与生效事件审核](DAILY_INCREMENTAL_EVENT_AUDIT.md) · [行业覆盖审核](INDUSTRY_EXPANSION_AUDIT.md)
'''
    (ROOT.parent/'reports/THREE_VIEW_NAVIGATION_AUDIT.md').write_text(text,encoding='utf8')
    print({'navigation_report_as_of':last['as_of'],'fund_windows':verify['unique_fund_windows']})
if __name__=='__main__':main()
