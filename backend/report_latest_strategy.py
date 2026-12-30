"""Current-strategy Markdown review; preserve historical research separately."""
import hashlib,json,shutil
from collections import Counter
from datetime import datetime,timezone
from decimal import Decimal as D
from pathlib import Path
ROOT=Path(__file__).resolve().parent;REPORTS=ROOT.parent/'reports'
def main():
    from report_market_completion import build
    market=build()
    read=lambda n:json.loads((ROOT/n).read_text(encoding='utf8'))
    data=read('latest-industry-estimate.json');ledger=read('etf-index-sector-ledger.json');weights=read('latest-index-weights.json');verify=read('latest-industry-verification.json')
    radar=read('rolling-radar-5d.json');etf=read('rolling-etf-flows.json');kinds=Counter(r['source_kind'] for r in data['index_weight_details'])
    def yi(v):return '—' if v is None else f'{D(v)/10**8:,.4f}'
    def pct(v):return '—' if v is None else f'{D(v):.2f}%'
    archive=REPORTS/'archive';archive.mkdir(exist_ok=True)
    previous=REPORTS/'PROJECT_REVIEW.md';backup=archive/'PROJECT_REVIEW_before_latest_weight_strategy.md'
    if previous.exists() and not backup.exists():shutil.copy2(previous,backup)
    sources=['history.sqlite','latest-industry-estimate.json','latest-index-weights.json','latest-industry-drilldown.json','etf-index-sector-ledger.json','rolling-radar-5d.json','rolling-etf-flows.json']
    sources.extend(['market-completion.json','index-close-supplements.json','sw-industry-price-history.json','sw-previous-close-estimates.json'])
    facts={'generated_at_utc':datetime.now(timezone.utc).isoformat(),'observation_as_of':data['as_of'],'baseline_date':data['baseline_date'],'method':data['method'],'latest_industry_only':True,
        'known_industry_flow_cny':data['allocated_sector_flow_cny'],'unknown_flow_cny':data['unknown_flow_cny'],'input_sample_flow_cny':data['input_flow_cny'],'sector_results':data['sector_rows'],
        'causal_claims_verified':False,'news_evidence':[],'data_provenance':[{'file':'backend/'+n,'sha256':hashlib.sha256((ROOT/n).read_bytes()).hexdigest(),'bytes':(ROOT/n).stat().st_size} for n in sources]}
    (REPORTS/'project-review-attribution-input.json').write_text(json.dumps(facts,ensure_ascii=False,indent=2),encoding='utf8')
    lines=['# 行业ETF资金搬家雷达｜项目总览与当前计算报告','',f'生成时间：{facts["generated_at_utc"]}。市场观察日：**{data["as_of"]}**；基期：**{data["baseline_date"]}**；五个申赎日：{data["dates"][1:]}。','',
        '## 一、当前交付范围','',
        '主页面采用“最新五日ETF申赎＋最新可用指数成分权重”的31行业敞口估算；一年历史保留单只ETF和指数组。行业历史按已披露持仓估算，不用当前权重倒填一年，不再以全年逐日行业权重作为本阶段硬验收条件。',
        '指数权重代理基金持仓，未完全覆盖现金、衍生品和跟踪差异。结果不是行业股票实际买卖额，不能识别国家队、实际交易账户或同一笔钱的跨行业转移。',
        '[打开网页](../real-radar.html) · [最新行业CSV](latest-industry-results.csv) · [逐ETF输入](latest-industry-funds.csv) · [逐指数权重日期](latest-industry-weight-dates.csv)','',
        '## 二、数据来源','',
        '- ETF份额：上交所、深交所经济日披露；保留原单位、来源及修订证据。',
        '- NAV：日终单位净值，交易所官方优先、东方财富补充；同代码同日匹配，不能用收盘价、IOPV、昨日净值或行情快照填缺。',
        '- 跟踪关系：指数公司产品目录、发行人产品资料与法律文件。新增159709→CNI:399285、512490→CSI:930955，由发行人明确标的及官方全名唯一匹配核实。MSCI、标普等剩余关系不凭简称猜代码或币种版本。',
        '- 权重：优先尝试中证、国证官方文件；已有官方缓存和公开历史归档补充。按不晚于观察日的最大经济日期选择，同日优先官方。更晚的第三方快照可作为明确标记的代理输入，不能冒称官方日度原始数据。',
        '- 股票行业：申万2021版31行业，以观察日有效区间及证券身份核对；代码、名称或市场不明时保留未知。行业价格涨跌独立使用申万行业价格指数。','',
        '## 三、映射与覆盖结果','',
        f'- 累计ETF台账{ledger["count"]}个代码；当前关系已核实{ledger["status_counts"].get("verified",0)}，待核实{ledger["status_counts"].get("pending",0)}，不适用{ledger["status_counts"].get("not_applicable",0)}。已核实关系不等于全部具备行情、权重或历史有效期。',
        f'- 当前境内分类候选{data["candidate_etf_count"]}只，五日份额／NAV完整{data["included_etf_count"]}只；其中关系已核实且权重可用{data["weighted_etf_count"]}只、{data["weighted_index_count"]}个指数。增强基准与待核关系不作为被动复制穿透，资金保留未分配。',
        f'- 权重采集目标{weights["requested_indices"]}个，已有合格快照{len(weights["records"])}个；仍缺{len(weights["missing"])}个。补采本轮问题{len(weights["refresh_issues"])}项，其中可能是官方访问限制或冷门文件缺失；不能把缓存可用写成最新官方刷新全部成功。',
        f'- 实际使用权重日期：**{"、".join(data["weight_date_range"])}**；最老{data["max_weight_age_calendar_days"]}天。来源类别：{dict(kinds)}。',
        f'- 权重样本基期规模覆盖当前完整资金参考池{pct(data["sample_baseline_aum_coverage_pct"])}；已识别行业规模占参考池{pct(data["identified_reference_baseline_aum_pct"])}。参考池经标的地域筛选，仍不是已审定全市场名录。',
        '本口径与旧版ETF季报前十大穿透的假设、样本及分母不同，不能把比例变化解释为真实持仓数据完整性同幅提高。旧版历史报告及原始复核文件保留归档。','',
        '## 四、计算公式与边界','', '```text',
        'ETF日净申赎 = (当日份额 − 前日份额 × 已核实当日折算倍数) × 同日单位NAV',
        'ETF五日净申赎 = 五个真实交易日的日净申赎之和',
        '行业权重 = 该指数最新可用快照中，归属该行业的成分权重之和',
        '行业五日敞口 = Σ ETF五日净申赎 × 对应指数行业权重',
        '行业基期规模敞口 = Σ ETF基期规模 × 对应指数行业权重',
        '行业敞口率 = 行业五日敞口 ÷ 行业基期规模敞口',
        '行业气泡：X=行业价格指数五日涨跌，Y=行业敞口率，面积近似对应期末规模敞口', '```','',
        '同一快照用于整个五日窗口，是当前结构下的代理估算，不是每天真实调仓。先逐只计算金额，不先加不同ETF份额再乘代表净值；行业权重不设置60%门槛、不归一化未知部分。尾差带符号单列。股息不机械当份额流出。',
        '权重经济日期不得晚于观察日；原始发布时间及修订可见性未全部核定，不称严格PIT。跨境、商品、债券、货币单列，不强塞申万行业；跨境申赎不直接等于资本外流。','',
        '## 五、统一观察日结果','',f'完整资金参考池五日净申赎{yi(data["input_flow_cny"])}亿元；已分配行业敞口{yi(data["allocated_sector_flow_cny"])}亿元；未分配及尾差{yi(data["unknown_flow_cny"])}亿元。','',
        '| 行业 | 五日涨跌 | 五日敞口／亿元 | 敞口率 | ETF数 | 指数数 |','|---|---:|---:|---:|---:|---:|']
    for r in sorted(data['sector_rows'],key=lambda r:D(r['flow_cny'] or 0),reverse=True):lines.append(f'| {r["label"]} | {pct(r["index_return_pct"])} | {yi(r["flow_cny"])} | {pct(r["flow_ratio_pct"])} | {r["etf_count"]} | {r["index_count"]} |')
    lines+=['','未分配原因：','', '| 原因 | 五日净敞口／亿元 |','|---|---:|']
    labels={'mapping_unverified_or_nonpassive':'关系待核／非被动跟踪','weight_unavailable':'权重未取得','stock_industry_unknown':'成分行业未知','rounding':'文件尾差'}
    for k,r in data['unknown_breakdown'].items():lines.append(f'| {labels[k]} | {yi(r["flow_cny"])} |')
    lines+=['','## 六、网页与一年历史','',
        f'行业默认页展示当前31行业热图、行业四象限、净敞口前十与明细。点击行业可下钻指数及ETF，摘要显示行业名、去重数量、金额和当前路径。逐指数展开显示权重日期、账龄、来源等级与证据。',
        f'ETF和指数组保留{len(radar["snapshots"])}个五日滚动窗口，范围{radar["snapshots"][0]["as_of"]}—{radar["snapshots"][-1]["as_of"]}。最新ETF资金可算{len(etf["snapshots"][-1]["rows"])}只，指数四象限完整{radar["snapshots"][-1]["complete_groups"]}/{len(radar["snapshots"][-1]["groups"])}组；指数缺行情不等于其ETF资金不可算。',
        '历史观察日逐日采用此前披露的ETF报告持仓，基期规模使用基期可用报告。季报可能仅含前十大，未识别敞口单列。历史估算与最新指数权重估算不可直接比较，未复原每日实际调仓。可下载[全年同口径持仓估算](industry-disclosed-history.csv)。','',
        '## 七、更新、验证与后续工作','',
        f'独立核对{verify["ETF_windows_raw_SQL_checked"]}个ETF五日窗口，对照原始SQLite的最大金额差{verify["max_cash_error_cny"]}元；行业边及基期规模对账通过，未向历史日期回填当前行业权重。金额守恒只证明计算自洽，不证明指数权重等于基金真实持仓。',
        '每日入口保留增量份额／NAV、公告及生效事件处理，增加当前权重刷新及最新行业重算。已确认拆分、换指标的、清算和退市按日期处理，待核公告不直接改数。',
        '本机计划任务已撤销；云端采集、存储、重算和发布尚未部署，07:30连续十交易日验收尚未通过。大模型新闻归因未接入；本报告数字包仅提供事实，不编造原因。',
        '剩余优先级：补正式跟踪关系和可用权重，核对来源与币种版本、跨境日期与披露时滞，再接云端调度和有来源的归因。免费源无法证明的关系继续待核，不以扩大数量为由降低证据标准。',
        '[关键公告审核](DAILY_INCREMENTAL_EVENT_AUDIT.md) · [旧版历史研究归档](archive/PROJECT_REVIEW_before_latest_weight_strategy.md)','']
    lines+=['## 首页看板与增量检查','',
        '圆环按正向、负向行业净额的绝对值合计计算占比，未分配金额单列。点击圆环切换方向，柱状图可进入行业贡献明细。折线展示含跨境的股票相关ETF池近60个窗口，每点为当期可算ETF的五日净申赎合计，样本会变化，重叠窗口不可相加。','']
    status=read('recent-history-update.json')
    history=read('disclosed-industry-history.json')['snapshots']
    gaps=[s['as_of'] for s in history if any(r['index_return_pct'] is None for r in s['sector_rows'])]
    lines.append(f"披露持仓口径共 {len(history)} 个窗口，首窗 {history[0]['included_etf_count']} 只，末窗 {history[-1]['included_etf_count']} 只。行业趋势线全程使用这一口径，点击可选日。最新日主表采用指数权重，样本范围不同。行业收益缺失窗口为 {', '.join(gaps) or '无'}，保留申赎敞口，缺收益不出点。")
    if status.get('end')==data['as_of']:
        lines.append(f"采集子流程记录 {status['result']}。原始失败步骤 "+('、'.join(s['script']+' '+str(s['args'][-1]) for s in status['steps'] if s['exit_code']) or '无')+'。')
    coverage=read('daily-index-coverage.json')
    lines+=['','## 四象限行情覆盖','',
        f"观察日 {market['day']}，基期 {market['start']}。原始价格缺口 {market['original_price_gaps']} 组。补采前可画 {market['before']} 组，新增 {market['added']} 组，当前 **{market['complete']}/{market['groups']}** 组可画。未画的 {market['groups']-market['complete']} 组详见[逐指数端点、来源及缺失原因](index-quote-coverage.csv)。",
        '按指数代码及交易日去重，已有官方收盘优先。补源顺序为中证区间行情、沪深交易所日线、东方财富、腾讯财经。沪深日线至少匹配三个重合日，第三方要求市场、代码和名称匹配，至少五个重合日且最大绝对差不超过 0.01 点。这些是项目验收规则。未用ETF价格推算指数点位。',
        '六个交易日内实际采用的补充收盘点共 '+str(sum(market['sources'].values()))+' 条。'+'、'.join(f'{k} {v} 条' for k,v in market['sources'].items())+'。同组可补多个日期，条数不能当作新增指数组数。','']
    if market['sw_reference']:
        check=market['validation']
        lines.extend([f"申万 31 行业有 **{market['strict_prices']}/{market['windows']}** 个窗口具备直接行情。{'、'.join(market['sw_reference'])} 另提供可关闭的[事后参考涨跌幅](sw-estimated-returns.csv)。依据下一交易日收盘点减去带符号的涨跌点反推前收，并核对涨跌百分比。直接行情和正式历史 CSV 仍保留空值。不可用于模拟当时可知的交易信号。",
            f"已有直接收盘点的 {check['comparisons']} 组对照中，{check['exact']} 组完全一致，最大观测误差 {check['max_observed_point_error']} 点。该误差不构成缺失日期的误差保证。"])
    if '2026-10-15' in market['sw_reference']:
        lines.append('申万趋势及日报缺少 10 月 15 日直接收盘。10 月 16 日反推的 15 日点位分别用作 15 日窗口的期末及 22 日窗口的基期。22 日自身有收盘点。两个窗口的 ETF 申赎金额均不受该估算影响。')
    if data['as_of']=='2026-12-28':
        lines.append('中证区间行情在 930903 返回 HTTP 403 后暂停，余下 149 组未继续请求。其他来源也未能提供这些组可验证的双端行情。')
        lines.append('[12月29日晚增量运行记录及故障恢复](INCREMENTAL_20261229.md)')
    if coverage.get('date')==data['as_of']:
        lines.append(f"指数采集请求错误 {len(coverage['errors'])} 项，中证延后 {len(coverage['csi_deferred_rate_limit_codes'])} 项。延后请求数与缺失指数组数分开统计。")
    lines+=['','## 跟踪关系与权重复查','','159509 的[基金资料](https://pdf.dfcfw.com/pdf/H2_AN202612241833101641_1.pdf)明确采用价格指数，[纳斯达克产品目录](https://indexes.nasdaqomx.com/Index/Overview/NDXTMC)列明景顺长城对应 NDXTMC。跨境单列，不参与境内行业分配。','']
    for item in weights['missing']:
        errors=[v['error'] for v in weights['refresh_issues'] if v['provider']==item['provider'] and v['index_code']==item['index_code']]
        lines.append(f"缺少 {item['provider']} {item['index_code']} 权重。"+' '.join(errors or ['没有合格快照']))
    lines+=['','| ETF | 披露标的或候选 | 待核原因 |','|---|---|---|']
    for r in ledger['records']:
        if r['verification_status']=='pending':
            lines.append(f"|{r['etf_code']} {r['name']}|{r.get('index_name') or '未取得'}|{r['pending_review']['reason_zh']}|")
    lines+=['','## 人工补证与 Agent 框架','',
        '已新增独立的本机证据审核工作台。自动列出跟踪关系、净值及指数组输入问题，上传文字资料后与目录核对并生成建议。重要映射修改需复核人确认，带生效日期写入覆盖记录后调用原有计算及复算脚本。未确认不修改正式映射，失败恢复有备份的结果。第一版限股票型被动ETF及已有中证、国证目录，未支持的关系保持待核。',
        '映射补证网址目前仍为用户提供的出处。归因模块现支持公开网址抓取、短原文核对、日期检查及新闻人工复核，尚无全网搜索服务。模型接口已实现但未配置和实际调用。',
        '归因日报区分当日与五日，展示31行业及主要ETF的贡献，数字引用及版本可查。新闻和原因需审核后发布，数据改变后要求重新生成。真实模型端点尚未验收，未以模型结果修改映射。',
        '[每日归因草稿](DAILY_ATTRIBUTION.md) · [归因验证报告](ATTRIBUTION_WORKFLOW_AUDIT.md) · [归因使用说明](../docs/ATTRIBUTION.md)',
        '[工作台说明与打开方式](../docs/AGENT_WORKBENCH.md) · [验证报告](AGENT_WORKFLOW_AUDIT.md) · [每日事实草稿](AGENT_DAILY_FACTS.md)','']
    text='\n'.join(lines);(REPORTS/'PROJECT_REVIEW.md').write_text(text,encoding='utf8');(REPORTS/'LATEST_INDUSTRY_ESTIMATE_AUDIT.md').write_text(text,encoding='utf8')
    browser=ROOT/'latest-browser-verification.json'
    if browser.exists():
        result=json.loads(browser.read_text(encoding='utf8'))
        passed=not result['errors'] and all(result['checks'].values())
        text+='\n## 网页实际浏览器检查\n\n'+f'真实无头Chrome：{"通过" if passed else "未通过"}，{sum(result["checks"].values())}/{len(result["checks"])}项。覆盖默认行业、31行业表、权重日期表、气泡数值提示、行业→指数→ETF下钻、三个视角切换、历史日不倒填、返回最新日及新增关系搜索。不是最小DOM验证；不代表公网部署或手机验收。\n'
        for name in ('PROJECT_REVIEW.md','LATEST_INDUSTRY_ESTIMATE_AUDIT.md'):(REPORTS/name).write_text(text,encoding='utf8')
    oldcsv=REPORTS/'project-review-sector-results.csv'
    if oldcsv.exists() and not (archive/oldcsv.name).exists():shutil.copy2(oldcsv,archive/oldcsv.name)
    shutil.copy2(REPORTS/'latest-industry-results.csv',oldcsv)
    (REPORTS/'THREE_VIEW_NAVIGATION_AUDIT.md').write_text('# 三个视角与下钻\n\n当前行业采用最新五日＋最新可用指数权重估算，历史行业按此前披露持仓估算；历史日期不提供当前权重行业回溯。行业→指数→ETF的贡献金额分开列示，不与基金整体申赎相加。\n\n数据、覆盖、权重日期及真实Chrome检查见[当前审核](LATEST_INDUSTRY_ESTIMATE_AUDIT.md)。旧版报告期持仓研究保留在历史审计文件，非当前主页面口径。\n',encoding='utf8')
    print({'report':'PROJECT_REVIEW.md','as_of':data['as_of'],'weighted_ETFs':data['weighted_etf_count'],'verified_mapping_pending':ledger['status_counts'].get('pending',0)})
if __name__=='__main__':main()
