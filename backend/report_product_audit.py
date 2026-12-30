"""Audit current delivery against the ETF radar product requirements."""
import json
from collections import Counter
from pathlib import Path
from build_sector_crossborder import sector_label

ROOT=Path(__file__).resolve().parent
def read(name):return json.loads((ROOT/name).read_text(encoding='utf8'))

def main():
    radar=read('rolling-radar-5d.json')
    etf=read('rolling-etf-flows.json')
    views=read('sector-crossborder-5d.json')
    report=read('daily-attribution.json')
    quality=read('history-quality.json')
    index=read('daily-index-coverage.json')
    universe=read('universe.json')
    actions=read('corporate-actions-machine-checked.json')['records']
    jump=read('share-nav-jump-candidates.json')['candidates']
    sw_path=ROOT/'sw-industry-exposure.json'
    sw=json.loads(sw_path.read_text(encoding='utf8')) if sw_path.exists() else None
    latest=radar['snapshots'][-1]
    fund=etf['snapshots'][-1]
    display=views['snapshots'][-1]
    weighted=read('weighted-industry-exposure.json')
    all_sector_codes=[code for row in display['sector_rows'] for code in row['etf_codes']]
    if len(all_sector_codes)!=len(set(all_sector_codes)):
        raise ValueError('sector aggregation double-counts an ETF')
    if not (latest['as_of']==fund['as_of']==display['as_of']==report['snapshots'][-1]['as_of']):
        raise ValueError('view dates differ')
    active_cross=set(display.get('crossborder_active_codes',views['crossborder_meta']))
    class_count=Counter(views['crossborder_meta'][r['code']]['label'] for r in display['crossborder_rows'])
    missing_count=Counter(views['crossborder_meta'][r['code']]['label'] for r in display['crossborder_missing'])
    pool_count=Counter(r['label'] for code,r in views['crossborder_meta'].items() if code in active_cross)
    csi_sources={r['code']:r['source'] for r in read('official-mappings.json')['records']}
    cni_sources={r['etf_code']:r.get('document_latest') or r.get('document_baseline')
                 for r in read('cni-reviewed-candidates.json')['records']}
    lines=['# 行业 ETF 资金雷达：需求核对与数据审计','',
           f'本地数据截止 **{latest["as_of"]}**；一年滚动图 {len(radar["snapshots"])} 个观察日（{radar["snapshots"][0]["as_of"]} 至 {latest["as_of"]}）。这不是十日 07:30 生产验收。',
           '', '## 已实现与边界', '',
           f'- **份额与单位净值**：交易所份额 {quality["counts"]["sse_shares"]+quality["counts"]["szse_shares"]:,} 条，同代码同日匹配 {quality["counts"]["matched_share_nav"]:,} 条，仍缺 {quality["counts"]["missing_nav_for_shares"]} 条。上交所当前 PCF 官方净值 {quality["counts"].get("nav_sse_official_candidates",0)} 条；历史 NAV 主要来自东方财富。详见 `NAV_DATA_AUDIT_REPORT.md`。',
           f'- **每日 ETF 清单**：最新交易所份额共有 {universe.get("latest_active_count","待核")} 只，清单累计保留 {len(universe["universe"])} 个代码；最新日首次在份额清单出现的代码 {", ".join(universe.get("new_codes_on_latest_day",[])) or "无"}，另有 {len(universe.get("inactive_codes_on_latest_day",[]))} 只不在最新日清单。新代码先取得基金资料，再进入待映射池；缺基期时不进入五日资金流。',
           f'- **逐只 ETF**：当前股票相关池 {len(etf["meta"])} 只；最新五日资金流可算 {len(fund["rows"])} 只，净值涨跌可绘制 {sum(r[5] is not None for r in fund["rows"])} 只。现金分红窗口的 ETF 保留申赎金额，净值涨跌暂不绘制。',
           f'- **按指数归并**：当前 {len(latest["groups"])} 组，最新完整 {latest["complete_groups"]} 组；同指数多只 ETF 先逐只计算，再汇总金额。所有可绘制组已经独立复算，见 `rolling-latest-precision-audit.json`。',
           f'- **拆分审核**：已记录 {len(actions)} 笔有公告依据的份额折算／拆分；新增核实 560660 于 2026-04-24 按 1:2 拆分。份额／净值反向跳变筛查目前仍有 {len(jump)} 笔待公告复核；待核记录会阻断相应窗口计算。',
           '- **拆分复算样例**：560660 的交易所份额由 2026-04-23 的 59,969,000 份变为 2026-04-24 的 119,938,000 份；按基金管理人公告的 1:2 拆分调整后，当日份额变动为 0 份，申赎估算为 0 元。若漏调会误记约 7,029.57 万元流入。[基金管理人公告](https://www.ncfund.com.cn/plat_files/upload/png_upload/20260420/202604201776673800200.pdf)。',
           f'- **31行业资金敞口**：按官方指数成分权重拆分已覆盖的境内股票ETF净申赎，含宽基；最新{sum(r["flow_cny"] is not None for r in weighted["sector_rows"])}/31个行业有权重贡献，样本{weighted["input_total"]["etf_count"]}只ETF。未知行业、未取得权重及尾差单列；取消60%／90%单归属门槛。指数权重是ETF持仓代理，属于敞口估算，不是行业股票实际交易。',
           f'- **跨境与黄金**：根据公开基金资料的跟踪标的、在最新日有交易所份额的基金分类 {len(active_cross)} 只；最新可计算 {len(display["crossborder_rows"])} 只，缺连续输入 {len(display["crossborder_missing"])} 只。黄金现货与黄金股票分开；跨境申赎不能直接解释为资本外流。',
           f'- **自动更新**：`daily_update.py` 可自动寻找最近沪深两所都有份额的日期，并按官方份额、上交所可用官方 NAV、东方财富缺口补充、指数、去重、计算、复核、报告顺序执行；生成 `daily-update-status.json`。本机工作日 06:15 定时任务已注册，当前为用户登录后运行；连续十个交易日的判定见 `UPDATE_SLA_REPORT.md`，目前未通过。电脑关机、未登录或数据源延迟可能导致逾时。',
           f'- **归因**：`daily-attribution.json` 当前为规则生成的数字事实，最新日 {len(report["snapshots"][-1]["facts"])} 条；未接入模型服务、公告与新闻证据，因此未生成原因判断或“同笔资金搬家”结论。',
           '', '## 跨境方向最新覆盖', '',
           '| 方向 | 当前归类 | 可计算 | 五日缺口 |', '|---|---:|---:|---:|']
    for label in sorted(pool_count):
        lines.append(f'| {label} | {pool_count[label]} | {class_count[label]} | {missing_count[label]} |')
    if sw:
        sw_counts=Counter(r['dominant_sector'] for r in sw['records'] if r['dominant_sector'])
        lines += ['', '### 官方成分底表联查进展', '',
                  f'已取得申万31个行业底表与{len(sw["records"])}个官方指数权重文件。所有可确认行业权重均参与敞口分配，不以最大行业比例筛选；最大行业只作描述，当前主方法见WEIGHTED_INDUSTRY_METHOD.md。',
                  '31行业的当前资金敞口估计、未归属权重和金额守恒检查详见 `SW_INDUSTRY_EXPOSURE_AUDIT.md`。申万历史股票行业区间已导入；历史指数权重、ETF变更有效期完整核验和原始发布时间仍待补齐，不使用当前持仓倒填整年。']
    lines += ['', '### 31行业主展示与金额复核', '',
              f'当前主表样本五日净申赎合计{float(weighted["input_total"]["flow_cny"])/1e8:+.4f}亿元，行业分配加未知项和尾差后的守恒差{weighted["conservation_error_cny"]}元。一个ETF可以在多个行业按权重出现，ETF只数不跨行相加。',
              '旧版24/31是单归属标签结果，不是行业数据完整率；现在原7个行业也按真实部分权重贡献敞口。完整结果与缺口见 [权重穿透审核](WEIGHTED_INDUSTRY_METHOD.md)。']
    lines += ['', '### 跨境与黄金最新日缺口明细', '',
              '| ETF | 方向 | 缺份额日 | 缺净值日 | 最近净值日 |',
              '|---|---|---|---|---|']
    for gap in display['crossborder_missing']:
        meta=views['crossborder_meta'][gap['code']]
        lines.append(f'| {gap["code"]} | {meta["label"]} | {", ".join(gap["missing_shares"]) or "—"} | {", ".join(gap["missing_nav"]) or "—"} | {gap.get("latest_nav_date") or "—"} |')
    lines += ['', '## 仍需完成的生产验收', '',
              '1. 接通并核对沪深交易所可追溯的一年历史日终 NAV；对剩余缺口逐条查明披露与上市状态。',
              '2. 建立指数到正式申万 31 行业的来源、代码和生效日期映射；主题、宽基、主动、商品、债券、货币保持分层。',
              '3. 修复或补充中证当日指数收盘点位来源。当前日中证仍缺 '+str(index.get('csi_missing_after',len(index['errors'])))+' 个点位，其中 '+str(len(index.get('csi_deferred_rate_limit_codes',[])))+' 个请求在连续 403 后暂停；不能以 ETF 市价替代。',
              '4. 核验跨境基金时区导致的 NAV 滞后；对纳指等方向显示最近完整日期，禁止以缺失值作零流入。',
              '5. 检查已注册定时任务的实际运行及失败通知，连续十个交易日记录北京时间 07:30 前的完成情况。',
              '6. 如接入模型归因，必须先接入可核验的当日公告和新闻，再将事实、假设和引用分栏。',
              '', '分类依据：[申万 2021 行业分类标准](https://wxweb.swsresearch.com/swsreport/2021_08/328340.pdf)；当前暂定分类仅为展示标签，不冒充该标准的正式指数映射。', '']
    (ROOT.parent/'reports'/'PRODUCT_REQUIREMENTS_AUDIT.md').write_text('\n'.join(lines),encoding='utf8')
    print(json.dumps({'date':latest['as_of'],'sector_categories':len(display['sector_rows']),
                      'sector_etfs':len(all_sector_codes),'crossborder':len(active_cross)},ensure_ascii=False))

if __name__=='__main__':main()
