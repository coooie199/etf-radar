"""Document actual integration evidence and remaining source requirements."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def main():
    read=lambda name:json.loads((ROOT/name).read_text(encoding='utf8'))
    history=read('history-quality.json')['counts'];roster=read('full-etf-history-audit.json')
    ledger=read('etf-index-sector-ledger.json');radar=read('rolling-radar-5d.json')['snapshots'][-1]
    index=read('daily-index-coverage.json');cross=read('sector-crossborder-5d.json')['snapshots'][-1]
    catalog=read('all-index-catalog.json')
    sw_path=ROOT/'sw-industry-exposure.json'
    sw=json.loads(sw_path.read_text(encoding='utf8')) if sw_path.exists() else None
    pit_path=ROOT/'sw-industry-pit-intervals.json'
    pit=json.loads(pit_path.read_text(encoding='utf8')) if pit_path.exists() else None
    lines=['# 数据源接入、真实映射与历史补采审计','',f'本次结果截止 {radar["as_of"]}。本报告区分官方上市清单、实际数据行、指数映射、行业归类，覆盖率不能互相替代。','',
    f'- 正式上市清单 {roster["listed_count"]} 只；累计代码台账 {ledger["count"]} 个；其中有指数代码证据 {ledger["mapped_index_count"]} 个，包含非股票资产。',
    f'- 交易所份额 {history["sse_shares"]+history["szse_shares"]:,} 行，与同日单位净值匹配 {history["matched_share_nav"]:,} 行；仍缺 {history["missing_nav_for_shares"]} 行。另有24只货币ETF缺少本项目官方份额历史，不能被上述行匹配率掩盖。',
    f'- 当前指数组 {len(radar["groups"])}，五日输入完整 {radar["complete_groups"]}；暂定行业 {len(cross["sector_rows"])}/31，跨境与黄金资金流可算 {len(cross["crossborder_rows"])} 只。数量随日期和披露变化。',
    f'- 中证官方历史目录当前 {len(catalog["records"])} 个指数，仍有历史采集错误 {len(catalog["errors"])} 个；当日收盘仍缺 {index.get("csi_missing_after","待核")} 个。历史目录有数据不代表每个指数每一天齐全，最终绘图按基期和期末端点逐一校验。',
    f'- 申万官方历史文件下载已恢复：导入{pit["source_rows"] if pit else 0}条有效归属记录，覆盖{pit["stock_codes"] if pit else 0}个股票代码。行业权重联查按权重经济日期选择有效归属；全年行业资金汇总仍受历史指数权重与原始发布时间缺口约束。',
    '', '| 来源 | 本轮实际处理 | 边界 |','|---|---|---|',
    '| 上交所 | 独立上市清单 F1 类与份额池核对；补入24只货币ETF；当前PCF净值按PRE_TRADING_DAY入库 | 不能用检索目录替代正式上市名单；货币万份收益不得充当单位净值 |',
    '| 深交所 | 官方ETF上市清单完整分页783只；修复下载代码尾部空格；份额单位统一为份 | 日期与代码精确匹配；缺失不前向填充 |',
    '| 中证指数 | 按真实指数代码低频补采官方收盘点位；归档官方产品表补回589610、589910的跟踪关系 | 历史跟踪关系仍需逐有效期审核；主题保持官方名称 |',
    '| 国证指数 | 使用已逐只核对的候选关系和官方行情；行业白名单保留证据 | 行业按官方成分权重与申万底表穿透；不按指数简称硬归单行业 |',
    f'| 申万研究 | 已取得31个一级行业官方成分表，{sw["stock_count"] if sw else "待核"}只股票，与{len(sw["records"]) if sw else "待核"}个中证／国证权重文件联查 | 当前快照，不回填历史；主展示无60%／90%门槛，未知部分单列，详见WEIGHTED_INDUSTRY_METHOD.md |',
    '| AKShare | 对照公开份额、净值与指数接口文档和源码 | 它是上游接口封装，不能消除上游空值、权限或限流 |',
    '| Tushare etf_share_size | 已核对文档提供总份额、规模、可选日终NAV，份额单位万份 | 8000积分权限，本机无可用token；尚未接通。文档提示约次日08:30更新，无法单独保证07:30要求 |',
    '| 东方财富 cwzb_017291 | 已尝试用户链接，本轮未能读取 | 财务指标页不能代替ETF每日份额与净值；须先核基金类型与标的 |',
    '', '## 计算与展示', '',
    '默认指数四象限聚焦行业与主题，另可选择暂定行业、官方主题、跨境已映射指数及全部指数。横轴仍为真实跟踪指数的五日收盘涨跌；ETF净值涨跌图另列，不与指数收益混称。右上趋势确认、左上逆势加仓、右下获利了结、左下趋势瓦解。',
    '逐只先算调整后的份额变化乘当日单位净值，再按指数汇总；以基期规模为分母。官方指数端点缺失时不替代为ETF市场价格。跨境合计只是本池申赎，不能证明资本外流或同笔资金从某行业搬入另一行业。',
    '', '## 逐项可复核文件', '',
    '`full-etf-history-audit.json`、`etf-index-sector-ledger.json`、`nav-missing-records.json`、`radar-data-gaps-latest.json`、`rolling-latest-precision-audit.json`、`UPDATE_SLA_REPORT.md`。',
    '', '来源文档：[AKShare基金接口](https://akshare.akfamily.xyz/data/fund/fund_public.html)、[Tushare份额规模](https://tushare.pro/document/2?doc_id=408)、[申万行业下载](https://www.swsresearch.com/institute_sw/allIndex/downloadCenter/industryType)。','']
    (ROOT.parent/'reports'/'SOURCE_INTEGRATION_AUDIT.md').write_text('\n'.join(lines),encoding='utf8')
    print('SOURCE_INTEGRATION_AUDIT.md')
if __name__=='__main__':main()
