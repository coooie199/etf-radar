"""Build a beginner-readable project review from current files, not stale prose.

Read-only with respect to source data and calculations. Outputs Markdown,
CSV result tables, and a structured attribution fact packet.
"""
import csv,hashlib,html,json,re,sqlite3
from collections import Counter,defaultdict
from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
from pathlib import Path

ROOT=Path(__file__).resolve().parent
REPORTS=ROOT.parent/'reports'
def read(name):return json.loads((ROOT/name).read_text(encoding='utf8'))
def number(value,places=2):return '—' if value is None else f'{D(str(value)):,.{places}f}'
def yi(value):return '—' if value is None else number(D(str(value))/D(10**8),4)
def pct(value):return '—' if value is None else number(value,4)+'%'
def export(name,rows):
    with (REPORTS/name).open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)

class Report:
    def __init__(self,title):self.title=title;self.blocks=[];self.toc=[]
    def section(self,title,key):self.blocks.append(('h2',title,key));self.toc.append((title,key))
    def sub(self,title):self.blocks.append(('h3',title))
    def p(self,text):self.blocks.append(('p',text))
    def bullets(self,items):self.blocks.append(('list',items))
    def code(self,text):self.blocks.append(('code',text))
    def table(self,headers,rows):self.blocks.append(('table',headers,rows))
    @staticmethod
    def inline(text):
        text=html.escape(str(text));text=re.sub(r'`([^`]+)`',r'<code>\1</code>',text)
        text=re.sub(r'\[([^\]]+)\]\(([^)]+)\)',r'<a href="\2">\1</a>',text)
        return re.sub(r'\*\*([^*]+)\*\*',r'<strong>\1</strong>',text)
    def save(self):
        md=['# '+self.title,''];body=[]
        for block in self.blocks:
            kind=block[0]
            if kind=='h2':md+=['## '+block[1],''];body.append(f'<h2 id="{block[2]}">{self.inline(block[1])}</h2>')
            elif kind=='h3':md+=['### '+block[1],''];body.append('<h3>'+self.inline(block[1])+'</h3>')
            elif kind=='p':md+=[block[1],''];body.append('<p>'+self.inline(block[1])+'</p>')
            elif kind=='code':md+=['```text',block[1],'```',''];body.append('<pre>'+html.escape(block[1])+'</pre>')
            elif kind=='list':
                md += ['- '+str(item) for item in block[1]]+[''];body.append('<ul>'+''.join('<li>'+self.inline(item)+'</li>' for item in block[1])+'</ul>')
            else:
                headers,rows=block[1:];md+=['| '+' | '.join(map(str,headers))+' |','|'+'|'.join(['---']*len(headers))+'|']
                md+=['| '+' | '.join(str(v).replace('|','／') for v in row)+' |' for row in rows]+['']
                body.append('<div class="table-wrap"><table><thead><tr>'+''.join('<th>'+self.inline(v)+'</th>' for v in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+self.inline(v)+'</td>' for v in row)+'</tr>' for row in rows)+'</tbody></table></div>')
        (REPORTS/'PROJECT_REVIEW.md').write_text('\n'.join(md),encoding='utf8')

def build():
    generated=datetime.now(timezone(timedelta(hours=8))).isoformat(timespec='seconds')
    ledger=read('etf-index-sector-ledger.json');industry=read('disclosed-industry-history.json');radar=read('rolling-radar-5d.json');etfs=read('rolling-etf-flows.json')
    current=next(s for s in reversed(industry['snapshots']) if s['included_etf_count']);day=current['as_of'];i=next(i for i,s in enumerate(radar['snapshots']) if s['as_of']==day)
    group_snapshot=radar['snapshots'][i];fund_snapshot=etfs['snapshots'][i];fund_rows={r[0]:r for r in fund_snapshot['rows']}
    holdings=read('historical-report-industry.json');plan=read('historical-holdings/report-plan.json');weights=read('archive-weight-coverage.json');prices=read('sw-industry-price-history.json')
    pit=read('sw-industry-pit-intervals.json');full=read('full-etf-history-audit.json');mapping_history=read('mapping-history-audit.json');cross=read('sector-crossborder-5d.json')
    calendar=read('trading-calendar-secondary.json');required_dates={d for d in calendar['dates'] if radar['first_share_date']<=d<=radar['last_share_date']}
    db=sqlite3.connect(ROOT/'history.sqlite');database={}
    for table in ('shares','nav','idx'):
        count,codes,start,end=db.execute('select count(*),count(distinct code),min(date),max(date) from '+table).fetchone()
        database[table]={'rows':count,'codes':codes,'start':start,'end':end}
    matched=db.execute('select count(*) from shares s join nav n on n.code=s.code and n.date=s.date').fetchone()[0]
    nav_sources=Counter()
    for source,count in db.execute('select source,count(*) from nav group by source'):nav_sources['东方财富单位净值' if source.startswith('EASTMONEY_NAV|') else '上交所PCF前交易日正式NAV' if source.startswith('SSE_PCF_PRIOR_DAY_NAV|') else '其他']+=count
    exchange_sources=list(db.execute('select exchange,count(*),count(distinct code) from shares group by exchange'))
    db.close();matched_pct=D(matched)/database['shares']['rows']*100
    known=sum((D(r['flow_cny']) for r in current['sector_rows'] if r['flow_cny'] is not None),D(0));unknown=D(current['unknown_flow_cny']);total=D(current['input_flow_cny'])
    sectors=sorted(current['sector_rows'],key=lambda r:D(r['flow_cny'] or 0),reverse=True)
    positive=[r for r in sectors if r['flow_cny'] is not None and D(r['flow_cny'])>0];negative=[r for r in sectors if r['flow_cny'] is not None and D(r['flow_cny'])<0]
    groups=sorted([g for g in group_snapshot['groups'] if g['complete']],key=lambda g:g['net_flow_cny'],reverse=True)
    funds=sorted(fund_snapshot['rows'],key=lambda r:r[1],reverse=True)
    sector_export=[{'as_of':day,'baseline_date':current['baseline_date'],**r} for r in sectors]
    group_export=[{'as_of':day,'provider':g['index_provider'],'index_code':g['index_code'],'index_name':g['index_name'],'return_pct':g['index_return_pct'],'flow_cny':g['net_flow_cny'],'flow_ratio_pct':g['flow_ratio_pct'],'baseline_aum_cny':g['baseline_aum_cny'],'end_aum_cny':g['end_aum_cny'],'etf_count':g['member_count']} for g in groups]
    fund_export=[{'as_of':day,'etf_code':r[0],'etf_name':etfs['meta'][r[0]]['name'],'flow_cny':r[1],'baseline_aum_cny':r[2],'end_aum_cny':r[3],'flow_ratio_pct':r[4],'nav_return_pct':r[5]} for r in funds]
    export('project-review-sector-results.csv',sector_export);export('project-review-index-results.csv',group_export);export('project-review-etf-results.csv',fund_export)
    drill=read('industry-drilldown.json');edges=next(s for s in drill['snapshots'] if s['as_of']==day)['funds'];electronics_position=drill['sectors'].index('电子')
    contributors=[]
    for code,values in edges:
        edge=next((r for r in values if r[0]==electronics_position),None)
        if edge:contributors.append({'etf_code':code,'etf_name':etfs['meta'].get(code,{}).get('name',code),'electronic_exposure_cny':edge[1],'total_etf_flow_cny':fund_rows[code][1]})
    contributors.sort(key=lambda r:D(r['electronic_exposure_cny']),reverse=True)
    by_fund_reports=defaultdict(list)
    for row in holdings['holdings_records']:by_fund_reports[row['etf_code']].append(row)
    for row in contributors[:10]:
        selected_reports={}
        for date in group_snapshot['dates']:
            options=[r for r in by_fund_reports[row['etf_code']] if r['economic_date']<=date and r['published_date']<date]
            if not options:continue
            doc=max(options,key=lambda r:(r['economic_date'],r['published_date']))
            evidence={k:doc[k] for k in ['document_id','economic_date','published_date','source']}
            evidence['extracted_text_sha256']=doc['document_sha256']
            pdf=ROOT/'announcement-evidence/documents'/(doc['document_id']+'.pdf')
            evidence['pdf_sha256']=hashlib.sha256(pdf.read_bytes()).hexdigest() if pdf.exists() else None
            selected_reports.setdefault(doc['document_id'],evidence)
            selected_reports[doc['document_id']].setdefault('used_for_dates',[]).append(date)
        row['historical_report_sources']=list(selected_reports.values())
    example_code=contributors[0]['etf_code'];db=sqlite3.connect(ROOT/'history.sqlite')
    example_shares={r[0]:(r[1],r[2]) for r in db.execute('select date,shares,source from shares where code=?',(example_code,))}
    example_nav={r[0]:(r[1],r[2]) for r in db.execute('select date,nav,source from nav where code=?',(example_code,))};db.close()
    factors={(r['code'],r['effective_date']):D(r['shares_per_old_share']) for r in read('corporate-actions-machine-checked.json')['records'] if r.get('verification_status','').startswith('issuer_announcement_')}
    example_rows=[]
    for position,date in enumerate(group_snapshot['dates']):
        factor=factors.get((example_code,date),D(1));cash=None if position==0 else (D(example_shares[date][0])-D(example_shares[group_snapshot['dates'][position-1]][0])*factor)*D(example_nav[date][0])
        example_rows.append({'etf_code':example_code,'date':date,'shares':example_shares[date][0],'unit_nav_cny':example_nav[date][0],
                             'split_factor':str(factor),'daily_flow_cny':str(cash) if cash is not None else None,
                             'shares_source_reference':example_shares[date][1],'nav_source_reference':example_nav[date][1]})
    example_total=sum((D(r['daily_flow_cny']) for r in example_rows if r['daily_flow_cny'] is not None),D(0))
    if abs(example_total-D(str(fund_rows[example_code][1])))>D('.01'):raise ValueError('Real worked example does not reconcile')
    export('project-review-worked-etf.csv',example_rows)
    gross_positive=sum((D(r['electronic_exposure_cny']) for r in contributors if D(r['electronic_exposure_cny'])>0),D(0))
    concentration=sum((D(r['electronic_exposure_cny']) for r in contributors[:5]),D(0))/gross_positive*100
    cash_methods={'primary_industry':'lagged_disclosed_holdings_proxy_not_daily_actual','nav':'same_economic_date_final_unit_nav_not_original_release_visibility','index_group':'mapped_members_whole_group_not_sector_contribution'}
    provenance_names=['history.sqlite','etf-index-sector-ledger.json','rolling-radar-5d.json','rolling-etf-flows.json','disclosed-industry-history.json','historical-report-industry.json','industry-drilldown.json','archive-weight-coverage.json','sw-industry-price-history.json','sw-industry-pit-intervals.json']
    if (ROOT/'critical-event-registry.json').exists():provenance_names.append('critical-event-registry.json')
    for name in ('announcement-delta.json','index-announcement-watch.json','daily-update-status.json','scheduled-task-status.json'):
        if (ROOT/name).exists():provenance_names.append(name)
    provenance=[{'file':'backend/'+name,'bytes':(ROOT/name).stat().st_size,'sha256':hashlib.sha256((ROOT/name).read_bytes()).hexdigest()} for name in provenance_names]
    facts={'generated_at_beijing':generated,'observation_as_of':day,'baseline_date':current['baseline_date'],'window_dates':group_snapshot['dates'],
           'market_archive_end':radar['last_share_date'],'industry_method':cash_methods,'ledger_counts':ledger['status_counts'],
           'industry_sample_etfs':current['included_etf_count'],'industry_candidate_etfs':current['candidate_etf_count'],
           'reference_pool_etfs':current['reference_complete_domestic_etf_count'],'sample_aum_coverage_pct':current['sample_baseline_aum_coverage_pct'],
           'recognized_reference_aum_pct':current['identified_reference_baseline_aum_pct'],'input_sample_flow_cny':str(total),'known_industry_flow_cny':str(known),'unknown_flow_cny':str(unknown),
           'sector_results':sector_export,'top_index_inflows':group_export[:10],'top_index_outflows':list(reversed(group_export[-10:])),
           'top_etf_inflows':fund_export[:10],'top_etf_outflows':list(reversed(fund_export[-10:])),
           'electronics_top_contributors':contributors[:10],'electronics_top5_share_of_positive_contributions_pct':str(concentration),
           'real_worked_etf':{'etf_code':example_code,'etf_name':etfs['meta'][example_code]['name'],'daily_rows':example_rows,'window_flow_cny':str(example_total)},
           'news_evidence':[],'causal_claims_verified':False,'data_provenance':provenance,
           'causal_rule':'Amounts describe creations/redemptions and estimated sector exposure, not the identity, motive, or physical path of the same money.'}
    (REPORTS/'project-review-attribution-input.json').write_text(json.dumps(facts,ensure_ascii=False,indent=2),encoding='utf8')
    report=Report('行业ETF资金搬家雷达｜项目全景、数据口径与计算结果报告')
    report.p(f'报告生成：{generated}（北京时间）。**市场归档截至{radar["last_share_date"]}；本报告结果统一使用最近可算日{day}，基期{current["baseline_date"]}。** 不将报告生成日期当作行情日期。')
    report.p('[打开雷达网页](../real-radar.html) · [归因用结构化数字包](project-review-attribution-input.json)。本文依据当前本地文件和实际实现生成；旧专题报告中的历史数量可能已经变化，以本文注明的观察日及来源文件为准。')

    report.section('一、项目做什么：从分散ETF提炼资金方向','overview')
    report.p('项目把分散在ETF中的份额、单位净值、跟踪指数和历史持仓信息，整理为“单只ETF → 跟踪指数 → 行业及主题”三个观察层级。目标不是追踪具体账户转账，而是观察一级市场净申赎及其行业敞口：哪些方向获得资金、哪些方向被赎回，以及价格与申赎是否同向。')
    report.code('交易所份额 + 日终单位净值 → 逐只ETF净申赎\nETF真实跟踪关系 → 指数组整体申赎 + 指数五日收益 → 指数四象限\nETF历史披露持仓 → 股票身份 → 当日有效申万行业 → 31行业资金敞口\n三个可视化视角 + 可核验明细 → 数字事实 → 再寻找公告／新闻支持原因假设')
    report.p('当前版本默认展示31行业，另有跟踪指数、单只ETF两个独立视角。三个视角共用观察日期，也可从行业逐层下钻。跨境与黄金单列，债券、货币不与股票行业资金混算；映射核验、来源与缺口留在页面下方。')
    report.table(['已经做成','仍未做成'],[['一年滚动五交易日计算、三个视角、下钻、悬停和CSV；真实数据与证据归档','全市场股票ETF一年完全覆盖、完整每日真实历史权重／历史映射有效期'],['官方目录与公告支持的当前映射核验、股票历史行业区间、历史报告持仓代理','全部由模型自动核实映射，或有新闻引用的每日模型归因'],['本地采集／重算脚本、静态部署包、真实Chrome检查','已发布公网网站、云端无人值守采集、连续10交易日07:30验收']])
    report.p(f'快速读结果：当前台账{ledger["count"]}个ETF代码，{ledger["status_counts"]["verified"]}个当前关系已核实；最近可算日有{current["included_etf_count"]}只行业样本。该样本整体五日净申赎{yi(total)}亿元，已识别行业敞口{yi(known)}亿元，其余{yi(unknown)}亿元保留未知。能看方向、能追到产品、能复算，但还不能宣称全市场每日真实行业资金或资金原因已被证明。')

    report.section('二、先分清几个概念','terms')
    report.table(['概念','本项目中的含义'],[['ETF','可申购赎回的基金产品。份额变化反映一级市场净创建／净赎回；交易所买卖ETF本身不一定改变总份额。'],['跟踪指数','基金跟踪的标的，不是一只基金。多只ETF可以跟踪同一指数；同代码在不同提供方或收益版本中不能直接视为同一标的。'],['行业／主题','行业采用申万2021版31个一级行业；跨行业主题可同时暴露于多个行业，不强塞一个行业。'],['净申赎估算','调整份额变动乘同日NAV，估计一级市场净发行价值；不等于二级市场主动买入额，也不保证全是现金交易。'],['行业资金敞口','把ETF申赎按股票行业权重拆分的估算，不是行业股票实际成交或基金经理实际调仓额。'],['历史代理与严格PIT','历史代理可以使用事后取得的历史报告；严格PIT还要求当时可见的原始发布时间、修订版本和有效关系。本项目尚未全部满足后者。']])

    report.section('三、数据从哪里来：实际使用与仅调研分开','sources')
    report.table(['数据','实际来源及入口','实际用法','限制'],[
        ['ETF名录与份额','[上交所](https://www.sse.com.cn/)／[深交所](https://www.szse.cn/)；ShowReport、基金规模／份额披露','保留ETF代码、份额经济日、原单位、转换及来源；构建名录及日份额','正式上市清单、每日份额池和累计代码台账不是同一数量。'],
        ['单位净值NAV','[东方财富历史单位净值](https://fundf10.eastmoney.com/)；上交所PCF的PRE_TRADING_DAY正式NAV','同代码、同经济日期匹配；官方已取得记录优先，东方财富补齐','实际大部分历史NAV来自东方财富；PCF的IOPV、收益指标、ETF收盘价均不替代日终单位NAV。'],
        ['ETF→指数','[中证](https://www.csindex.com.cn/)／[国证](https://www.cnindex.com.cn/)产品目录；基金法律文件；恒生、NASDAQ、FTSE等提供方材料','目录代码、发行人跟踪标的及正式代号交叉核对，冲突保留','当前关系核实不证明一年每一天都有效；增强基准不是被动复制关系。'],
        ['指数行情','中证index-perf；国证官方行情接口','按跟踪指数端点计算收益，国证部分行情在原JSON中读取，不仅来自SQLite idx表','未匹配端点留缺，不用基金收盘价代替。'],
        ['股票历史行业','[申万官方分类下载](https://www.swsresearch.com/institute_sw/allIndex/downloadCenter/industryType)的SwClassCode_2021.xls、StockClassifyUse_stock.xls','记录计入日，以下一条变更计入日作为上一归属的排除日','有效日期重建不等于已证明原始披露时间；末条开放区间不代表股票持续在市。'],
        ['ETF实际历史持仓','基金公司年报、半年报、季报；[东方财富公告目录](https://api.fund.eastmoney.com/f10/JJGG)与[公告PDF](https://pdf.dfcfw.com/)作为分发入口','核对基金身份、报告经济日、披露日和股票权重；主行业曲线的持仓依据','年报／半年报解析完整股票表，季报通常仅前十大；其余资产未知，不归一化。'],
        ['历史指数权重','FTShare公开gateway历史归档；[开源访问线索](https://github.com/xianyu22/FTdata/blob/main/scripts/index/get_index_weight.py)','保留月末／调样日真实快照及原响应，股票按经济日穿透；用于补证与历史颜色／筛选','第三方归档不是已授权的官方每日原始权重；原始发布时间与上游链路未全证实。主年度行业曲线不靠这些月末值倒填每日。'],
        ['申万行业行情','申万官方trend与index_analysis_report日报','同一行业代码、同一经济日补缺；重叠记录先核对，冲突不覆盖','10月15日仍缺记录；不拿邻近日期价格代替。'],
        ['交易日历','[新浪交易日历](https://finance.sina.com.cn/realstock/company/klc_td_sh.txt)，参考AKShare解码','独立于份额收到日期，取真正六个端点以构成五个交易日','份额全市场漏一天时不能跳过该日算五条记录。'],
        ['工具与未接通服务','[AKShare基金文档](https://akshare.akfamily.xyz/data/fund/fund_public.html)提供接口封装／源码线索；Tushare等只做能力和权限调研','Python采集清洗计算、SQLite存储，HTML/CSS/JavaScript离线展示','AKShare不是上游披露机构；未接通的付费数据和模型服务不能算已取得数据。']])
    report.p('原始响应、PDF、抽取文本、来源URL、抓取／保存时间及部分哈希保留在backend下。正式指数代码、经济日、披露日、抓取日和报告生成日分别看待；目前尚未对所有数据建立完整的原始发布时间与修订可见性链。')
    report.sub('3.1 复现时具体查哪个接口／归档')
    report.table(['用途','现有接入方式','本地证据'],[
        ['上交所份额','query.sse.com.cn/commonQuery.do；sqlId=COMMON_SSE_ZQPZ_ETFZL_XXPL_ETFGM_SEARCH_L；STAT_DATE=经济日期','industry-raw/sse-日期.json及.meta.json的url、retrieved_at、sha256'],
        ['深交所份额','www.szse.cn/api/report/ShowReport；CATALOGID=scsj_fund_jjgm、TABKEY=tab1、txtStart／txtEnd、jjlb=ETF','szse-shares.json保存标准化份额及source URL'],
        ['上交所正式NAV','commonQuery.do；sqlId=COMMON_SSE_CP_JJLB_ETFJJGK_GGSGSHQD_JBXX_C、FUNDID2=ETF代码；核对PRE_TRADING_DAY','official-nav/sse/日期.json；当前接口不是任意历史日期查询'],
        ['东方财富NAV','api.fund.eastmoney.com/f10/lsjz；fundCode、pageIndex、pageSize、startDate／endDate','fund-history/代码.json的nav_rows；单位净值字段DWJZ，日期FSRQ'],
        ['中证行情','www.csindex.com.cn/csindex-home/perf/index-perf；indexCode、startDate／endDate','all-index-catalog.json及history.sqlite的idx来源'],
        ['国证行情','hq.cnindex.com.cn/market/market/getIndexDailyDataWithDataFormat；indexCode、startDate／endDate、frequency=day','industry-raw/cni-index/代码.json的source_url和daily_sources'],
        ['公告及持仓','api.fund.eastmoney.com/f10/JJGG目录；pdf.dfcfw.com/pdf/H2_公告ID_1.pdf','historical-holdings/report-plan.json；announcement-evidence/documents/原PDF与TXT'],
        ['申万行情','www.swsresearch.com/institute-sw/api/index_publish/trend/；swindexcode、period=DAY；缺口再用index_analysis/index_analysis_report/','industry-prices/原响应；sw-price-supplement-audit.json逐日期补源'],
        ['第三方历史权重','market.ft.tech/gateway/api/v1/market/data/index/index_weight_summary；index_code、page、page_size','historical-weights/ftshare/原JSON、抽查Excel；旧data路由已迁移，限流不绕过']])
    report.p('以上说明现有实现，不承诺这些未认证接口永久稳定；请求参数、原始响应和日期核对优先于仅看函数名。图表数据最终来自标准化本地数据，不直接把一个网页数值照搬成行业资金。')

    report.section('四、采集、清洗与异常处理','quality')
    report.bullets(['ETF代码保留六位，日期统一YYYY-MM-DD，份额统一“份”，NAV统一“元／份”，金额计算用元，页面除以10^8展示亿元。上交所TOT_VOL原万份×10000；深交所已标准化份额按份入库。',
        '以ETF代码＋经济日期作主键去重；多来源NAV先保留候选，再选官方优先记录，异常差异留审计，不跨日期匹配。',
        '拆分／合并仅使用公告字段核验后的因子；可疑份额／NAV反向跳变先暂停窗口，不凭大涨跌自行认定拆分。现金分红不改份额、不机械扣成申赎流出。',
        '新上市或基期没有份额的基金不硬补基期；当未来窗口有完整基期和五日连续输入时可纳入。退市基金历史保留，当日池按已记录生命周期规则排除，不将清算或缺失当申赎。',
        '目前机器核验折算记录'+str(len(read('corporate-actions-machine-checked.json')['records']))+'条；这不是宣称所有历史公司行动都已覆盖。已知换指／编制修订跨窗时阻断完整指数绘图。',
        '没有记录与真实零是两回事：缺份额、缺NAV、未核折算、缺历史报告、缺价格分别保留。原始份额、NAV和行情不前向填补、不把空值显示为零；历史报告权重的冻结延用则是另行声明的代理模型，不能称为当日真实权重。'])
    report.table(['数据库当前内容','记录行数','覆盖代码数','经济日期范围'],[[k,number(v['rows'],0),number(v['codes'],0),v['start']+'—'+v['end']] for k,v in database.items()])
    report.table(['实际选用NAV来源','行数'],[[k,number(v,0)] for k,v in nav_sources.items()])
    report.p(f'份额行与同日NAV匹配{matched:,}/{database["shares"]["rows"]:,}，匹配率{number(matched_pct,4)}%，缺{database["shares"]["rows"]-matched:,}行。这个分母只含**已经取得的份额记录**，不能证明全市场、全部应有交易日均完整。归档名录审计另有{full["status_counts"]["no_official_share_history"]}只无官方份额历史；不能被很高的行匹配率掩盖。')

    report.sub('4.1 每日增量采集与关键公告检查')
    if (ROOT/'announcement-delta.json').exists() and (ROOT/'critical-event-registry.json').exists():
        delta=read('announcement-delta.json');events=read('critical-event-registry.json')['events']
        confirmed=[e for e in events if e['status']=='confirmed'];pending=[e for e in events if e['status']!='confirmed']
        publishers=read('index-announcement-watch.json') if (ROOT/'index-announcement-watch.json').exists() else {'records':[],'errors':[]}
        report.table(['检查项目','本次结果','范围与边界'],[
            ['基金公告检查',f'{delta["checked_codes"]}/{delta["requested_codes"]}个ETF代码；{delta["start"]}—{delta["end"]}',f'重叠回看14个日历日，接口异常{len(delta["errors"])}项；失败保留上次成功状态并补查'],
            ['关键候选',f'{len(events)}条ETF—公告记录；已确认{len(confirmed)}，待核{len(pending)}','多份公告可对应同一经济事件，执行按基金、事件及日期去重'],
            ['结构／生命周期待核',sum(e['kind']!='subscription_status' for e in pending),'其余多为申赎安排候选；待核不自动改成折算因子或新映射'],
            ['独立指数公告目录',f'{len(publishers["records"])}条近期公告；请求问题{len(publishers["errors"])}项','中证官方搜索与国证公开目录，不证明全提供方、全语种及全部分页完整']])
        report.bullets(['每日入口backend/daily_update.py默认调用daily_incremental_update.py；按独立日历补近期份额和同日NAV，再增量合并公告目录、检查事件、重算并对账。全源研究刷新保留--full-refresh入口。',
            '原文ETF身份、生效日期及事件字段明确后才执行：拆分按生效日调整份额差分；跟踪切换保留前后指数与提供方，跨切换窗口阻断指数可比性，行业穿透不能继续使用切换前持仓。',
            '普通指数调样不等于ETF换标的，新指数发布不意味着现有基金自动转跟；没有对应日期的真实权重时，不凭公告名称编造。暂停／恢复申赎只作状态提示，不制造零流入。'])
        from fund_status import lifecycle
        event_rows=[];seen=set()
        for event in confirmed:
            if event['kind']=='subscription_status':continue
            key=(event['etf_code'],event['kind'],event['effective_date'])
            if key in seen:continue
            seen.add(key);event_rows.append([event['etf_code'],event['kind'],event['effective_date'],lifecycle(event['etf_code'],day),f'[公告原文]({event["source"]})'])
        if event_rows:report.table(['ETF','事件','生效／最后运作日','本报告观察日状态','证据'],event_rows)
        report.p('例：530080最后运作日为2026-11-13，该日历史保留，从次日起退出正常运作统计；终止上市日期为2026-12-31，此前标为清算阶段而非已退市。清算期间无日常NAV与普通采集故障分开。按经济生效日修订历史，不表示当时已经知道全部后续公告。')
        report.p('[每日增量与事件审核](DAILY_INCREMENTAL_EVENT_AUDIT.md) · [逐公告台账](announcement-event-ledger.csv)。')
    report.sub('4.2 实际执行与调度状态')
    if (ROOT/'daily-update-status.json').exists():
        update=read('daily-update-status.json')
        report.p(f'最近流程结果：{update.get("result","未知")}；目标观察日{update.get("as_of","未知")}；结束时间{update.get("finished_at_beijing","未记录")}。partial表示流程完成但仍有数据或核验缺口，不代表全量通过。')
    report.p('本机07:00计划任务已按用户希望后续改用云端的方向撤销，当前没有本地后台定时更新。每日增量入口已实际运行；云端定时采集、存储、重算与网页发布尚未部署，连续十交易日07:30验收仍未通过。')

    report.section('五、映射条件、结果与不能混用的覆盖数量','mapping')
    report.sub('5.1 ETF→指数：以标的证据为准')
    report.bullets(['指数代码清洗后保留提供方命名空间，如CSI:000300。后缀清洗是形成候选，不意味着所有同代码、同名或本币／人民币、价格／全收益变体都相同。',
        '中证／国证正式产品关系、发行人法律文件中的标的代码或可唯一对齐的正式名称，是当前核实证据；境外提供方关系再对照发行人材料。多来源冲突进入待核，不将一个ETF全额放入多个指数组。',
        '“verified”只表示当前ETF—指数／基准身份有证据；行业权重、行情版本及历史有效期是另外三项，不随之自动通过。',
        '增强ETF的业绩比较基准单列；没有被动跟踪标的不硬造指数。跨境、商品、债券、货币按实际标的和基金资料分层，资产标签仍有待复核项，不能把所有标为股票的基金都当纯A股。'])
    report.p('现有matching_key主要是“提供方＋代码”；币种与收益版本的全面核验尚未完成，不能宣称所有变体歧义已经消除。中证的行业／主题分类与申万31行业也不是同一套分类，不能直接互换名称。')
    report.table(['状态','ETF代码数','解释'],[['当前已核实',ledger['status_counts'].get('verified',0),'包含不同资产的指数关系及增强基准，不等于全部都能画行业图'],['待核实',ledger['status_counts'].get('pending',0),'证据、正式代号／版本或冲突尚未解决，不等于停牌'],['不适用指数归并',ledger['status_counts'].get('not_applicable',0),'主要为无被动跟踪标的／货币等，不等于基金数据应删除'],['未匹配',ledger['status_counts'].get('unmatched',0),'当前台账此状态数量；待核实与未匹配不是同一个概念']])
    report.p(f'累计台账{ledger["count"]}个代码；归档正式名录核对文件为{full["listed_count"]}只（截至{full["as_of"]}的那一轮名录口径，本报告未重抓最新上市清单）。两者不是同一时间／生命周期集合，不能简单相减当作漏采数量。')
    report.table(['当前已核实关系提供方','ETF代码数'],[[provider,count] for provider,count in Counter((r.get('index_identity') or {}).get('provider','UNKNOWN') for r in ledger['records'] if r['verification_status']=='verified').most_common()])
    report.p(f'其中增强基准关系{sum(r["relation_type"]=="enhanced_benchmark" for r in ledger["records"])}只，不能再把它们作为额外ETF数加到已核实总数上。历史端点审核文件的区间是{mapping_history["window"][0]}至{mapping_history["window"][1]}：{mapping_history["status_counts"]["endpoint_documents_consistent"]}只两端文件一致、{mapping_history["status_counts"]["change_notice_review"]}只需查变更、{mapping_history["status_counts"]["needs_document_review"]}只需补材料；这些仅是历史支持证据，不证明整年每日有效，也不能自动延伸为12月24日全部通过。')
    report.table(['待核实ETF现有类型标签','数量'],[[kind,count] for kind,count in Counter(r['fund_type'] or '未知' for r in ledger['records'] if r['verification_status']=='pending').most_common()])
    report.p('剩余名单中，商品、债券本来不进A股31行业主池，境外股票另列；标签为股票型也可能含港股通产品，不能把所有待核实项都理解成“A股行业漏算”。原始材料与逐只待核原因见[剩余映射表](mapping-remaining-reasons.csv)。')
    report.sub('5.2 股票→行业：穿透分配，不硬贴单标签')
    report.p(f'已导入申万{pit["source_rows"]:,}条历史归属记录、{pit["stock_codes"]:,}个股票代码及31行业分类。对资金日d，选择in_date≤d且d＜out_date的唯一归属；末条为开放记录。股票代码和名称身份不能确认或旧分类不能对应SW2021时，保留未知。')
    report.p('5946个代码包含历史代码和旧归属，不等于5946只当日在市股票；开放区间也不能替代上市、退市状态审核。')
    report.p('同一主题可以有电子、计算机、通信等多行业权重；各行业仅分得对应比例。主表不设置“最大行业≥60%／已识别≥90%才能计入”的门槛；旧审计里这些是历史项目标签规则，不是行业资金缺失标准。图中最大行业颜色也只是描述，不把整个指数资金归到一个行业。')
    report.p(f'指数归并与行业穿透是两条相互补充的路径。有真实ETF历史持仓时，可以直接从ETF到股票再到行业，不必等指数行情补齐；有ETF份额和NAV也能先算单ETF资金。当前已核实{ledger["status_counts"].get("verified",0)}个关系，{day}行业窗口实际纳入{current["included_etf_count"]}只；其余基金可能缺历史报告或其他输入，不能把差额全算成行情或NAV缺失。两条路径存在时也不能重复加入同一ETF。')
    report.table(['数量口径','当前值','不能被理解成什么'],[['累计ETF台账',ledger['count'],'不是当前全部股票ETF'],['股票相关资金计算池',len(etfs['meta']),'不是都已完成行业历史穿透'],['指数四象限计算池',len(group_snapshot['groups']),'不是申万行业数量，也不是包含全部已核实关系'],['历史持仓采集候选',len(plan['target_codes']),'是本批采集范围，不是所有ETF'],['有可用历史报告的ETF',len({r['etf_code'] for r in holdings['holdings_records']}),'不是每个窗口都能使用所有报告'],[day+'行业窗口实际样本',current['included_etf_count'],'不是全市场行业资金总额']])

    report.section('六、所有主要衍生指标怎样计算','formulas')
    report.p('记i为ETF，g为指数组，h为行业；t0是窗口开始前一个交易日，t1…t5为五个交易日。S为份额，NAV为当日正式单位净值，k为公告核实的“新份额／旧份额”折算倍数，P为指数收盘点位。百分比统一在最后乘100。')
    report.sub('6.1 单只ETF：先算金额，再做汇总')
    report.code('调整后份额变化 ΔS(i,t) = S(i,t) − S(i,t−1) × k(i,t)\n当日净申赎 F(i,t) = ΔS(i,t) × NAV(i,t)\n规模 A(i,t) = S(i,t) × NAV(i,t)\n五日净申赎 F5(i) = Σ[t=t1…t5] F(i,t)\n五日净流入率 Q5(i) = F5(i) ÷ A(i,t0) × 100%')
    report.p('这与[CFRA公布的ETF资金流方法](https://www.cfraresearch.com/blog/analyzing-etf-flow-trends-for-trading-investment-analysis/)采用同日份额变化与日终NAV并调整拆分的思路一致。它估计净发行价值，不使用收盘价、IOPV或二级市场主动买卖额冒充申赎；不能用“期末规模－期初规模”代替，因为规模变化还含市场涨跌。')
    report.code('ETF图的横轴（没有已知现金分红时）\n  R_NAV(i) = [NAV(i,t5) × Π k(i,t) ÷ NAV(i,t0) − 1] × 100%\n若窗口有现金分红，当前实现保留资金计算，但ETF图收益留空，\n直到分红调整收益核实；不把原始单位净值降幅当总收益。')
    report.sub('6.2 指数组：同一经济标的的成员合并')
    report.code('指数五日收益 R(g) = [P(g,t5) ÷ P(g,t0) − 1] × 100%\n指数组净申赎 F5(g) = Σ[i∈该窗口有效成员] F5(i)\n基期规模 A0(g) = Σ A(i,t0)；期末规模 A5(g) = Σ A(i,t5)\n指数组净流入率 Q5(g) = F5(g) ÷ A0(g) × 100%')
    report.p('不能先加总不同ETF的份额再乘一个代表NAV。成员需在基期已有上市／份额基础，按记录的退市规则排除不再在市者；已知换指／编制修订跨窗阻断完整图。指数主计算输出要求全部有效成员输入齐全、基期规模有效且行情端点完整，不完整时不输出一个看似全组的部分金额。映射详情里的现金汇总可以在成员资金齐全时独立于行情展示，两者完整标准不同，页面会分别说明。')
    report.sub('6.3 年度主行业曲线：ETF实际历史披露持仓代理')
    report.code('每个资金日t选报告 r(i,t)：\n  报告经济日 ≤ t，且报告披露日期 < t；在合格报告中取最近经济日\n  只知道披露日期时，保守地从之后一天允许使用\n股票行业权重 w(i,h,t) = Σ[股票属于h] 报告中“占基金净资产比例” ÷ 100\n行业日敞口 E(h,t) = Σ[i∈本窗口统一可算样本] F(i,t) × w(i,h,t)\n行业五日敞口 E5(h) = Σ[t=t1…t5] E(h,t)\n行业基期规模敞口 B0(h) = Σ A(i,t0) × w(i,h,t0)\n行业净流入率 Q5(h) = E5(h) ÷ B0(h) × 100%\n行业五日涨跌 = [申万行业指数(t5) ÷ 指数(t0) − 1] × 100%')
    report.p('持仓权重在报告间冻结，未校正价格漂移和真实调仓；股票行业归属按资金日的历史有效区间联查。行业收益是对应申万指数收益，不是ETF收益的加权平均。不同的ETF逐只分配后再加总；主题不硬归属，不将整笔资金重复记给每个行业。')
    report.code('未知日敞口 U(t) = Σ F(i,t) × [1 − Σh w(i,h,t)]\n未知五日敞口 U5 = Σ U(t)\n同样本校验：Σh E5(h) + U5 = Σi F5(i)\n同样本基期规模：Σh B0(h) + 未知基期规模 = Σi A(i,t0)')
    report.p('未知包含未披露股票、不能确认行业、非股票净资产和报告尾差，不全是现金。负申赎时未知项也可能为负，不是数据错误。季报前十大不放大到100%。没有输入的行业留空，不能因没有识别出权重就判定资金为零。')
    report.sub('6.4 三个覆盖比例：分母不同')
    report.code('样本规模覆盖率 = 可算报告样本基期规模 ÷ 参考池基期规模\n样本内部行业已识别率 = Σ行业基期规模敞口 ÷ 可算报告样本基期规模\n参考池行业识别覆盖率 = Σ行业基期规模敞口 ÷ 参考池基期规模\n参考池 = 当前境内分类中该窗口份额／NAV等输入完整的ETF集合')
    report.p('参考池分类仍有待核项，不是已审定的历史全市场股票ETF名录；候选采集带有当前清单和历史规模选样偏差。这些比例衡量规模，不是资金真实交易完整率，也不是原因判断的置信度。')
    report.sub('6.5 下钻、图形和其他衍生显示')
    report.table(['显示项目','实际算法／规则'],[['行业→指数→ETF贡献','从同一ETF—行业边出发，每个基金在同一行业只进入一个可用指数组；增强、冲突、无关系和已知换指受阻者单列。分组贡献相加对回行业，ETF贡献相加对回组。整体ETF申赎和行业贡献不能相加。'],['指数气泡','X=指数五日收益，Y=指数组流入率，半径=29×sqrt(期末规模／当前筛选最大期末规模)，故面积正比规模；更换筛选／日期会重新归一化，不能比较不同画面的绝对半径。'],['单ETF气泡','X=拆分调整NAV收益，Y=ETF流入率；半径=max(2.5,22×sqrt(期末规模／筛选最大规模))。最小可点击半径使极小ETF面积不再严格等比例。'],['象限','右上上涨且流入=趋势确认；左上下跌且流入=逆势加仓；右下上涨且流出=获利了结；左下下跌且流出=趋势瓦解。标签是观察描述，不是原因或预测。当前代码把零放在非负侧，轴上点不应强解释。'],['颜色和热力','行业页绿／红表示净敞口正／负，灰色表示缺失；表格透明度随绝对金额相对当日最大值变化。指数颜色描述最大历史行业敞口或主题，不能代替分配权重。'],['柱状排名','按金额或流入率排序。ETF条形宽度=绝对净流入／当前筛选最大绝对净流入；不是市场占比。'],['历史趋势','每个点是一日观察下的滚动五日金额或流入率。相邻窗口有重叠，不得把整条曲线求和当年度净流入；缺口断线，悬停保留该缺失日。'],['数值格式','原始计算金额元，页面／本报告主表转亿元=元÷10^8；百分率保留若干位仅为显示。复核用未格式化字段，避免把显示舍入差当算法错误。']])
    report.sub('6.6 另外两种权重口径与跨境待补项')
    report.p('历史指数权重归档的某个真实日期，可按成分股票历史行业联查得到行业权重；在“当前快照补充审计”中，用对应指数ETF申赎乘该权重是指数成分代理，不是基金实际持仓。原四个报告期末截面则用该期真实持仓代理该五日窗口，报告公布晚于经济日，属于事后回溯。两者都不能直接冒充主年度曲线的每日真实权重。归档权重尾差=100%－已列权重合计，单列而不归一化。')
    report.code('跨境需分列（尚未全部接通）：\n海外指数本币五交易日收益 = P_外(t5)/P_外(t0) − 1\n同区间人民币收益 = (1+本币收益) × [FX(t5)/FX(t0)] − 1\n  FX须为人民币／外币，两个端点采用一致估值时刻\nETF折溢价 = 相同经济日ETF收盘价 ÷ 正式单位NAV − 1\nETF申赎率仍按境内基金份额、人民币NAV及其交易日窗口计算')
    report.p('海外与境内的五个交易日可能不同，需显示端点及休市时最近有效日。原始NAV披露时刻、历史暂停申购／暂停赎回、汇率及对齐ETF收盘价证据不完整时，相关指标显示未知；份额不变也不能证明申赎正常开放。不能把人民币ETF NAV收益冒充海外指数人民币收益，更不能从跨境申赎直接断言资本外流。')
    report.p('当前指数主计算若包含境外指数，收益仍按境内窗口的两个端点计算；在当地交易日历未核定前，只能理解为“相同端点区间收益”，不能称其为海外五个交易日收益。相关跨境四指标列尚未全部接入，不能把设计公式当成已经完成。')

    report.sub('6.6 下钻路径摘要与快捷操作')
    report.p('桌面路径摘要显示所选行业名、进一步选中的指数名、相关指数数、行业ETF去重数和当前路径ETF数；同时显示五日行业敞口、基期敞口净流入率及行业价格涨跌。独立指数／ETF视角标为整体申赎，不与行业贡献相加。')
    report.p('支持保留当前视角快捷换行业、返回所选行业、清除下钻路径恢复全池；日期变化同步更新名称、成员、金额及缺口。映射核验表与公告检查仍在核心图表下方。[三视角与下钻审核](THREE_VIEW_NAVIGATION_AUDIT.md)。')
    report.section('七、用一个小例子理解公式','example')
    report.p('下例仅用于教学，**不进入真实结果**。假设五日中仅一天有份额变化，其余天份额不变，无分红拆分：甲ETF基期100万份、NAV1.90元，期末110万份、变化日NAV2元；乙基期200万份、NAV1.05元，期末195万份、变化日NAV1元。')
    report.code('甲净申赎 = (110−100)万份 × 2元 = +20万元\n乙净申赎 = (195−200)万份 × 1元 = −5万元\n指数组净申赎 = +15万元\n基期规模 = 100万×1.90 + 200万×1.05 = 400万元\n流入率 = 15/400 = 3.75%；期末规模=220万+195万=415万元\n若该指数五日1000点→1020点，X=+2%，Y=+3.75%\n\n单看甲ETF的20万元，假设当日历史报告权重：\n电子50%、计算机20%、未知30% → +10万、+4万、未知+6万\n乙仍要按自己的报告单独分配，再加到行业总额。\n\n纯1:2拆分：100万份→200万份，k=2\n调整后份额变化=200万−100万×2=0，不产生虚假净流入。')

    report.section('八、当前数据完整性：能算多少，缺什么','coverage')
    report.table(['指标','当前结果','范围说明'],[['观察窗口',f'{len(radar["snapshots"])}个；{industry["snapshots"][0]["as_of"]}—{industry["snapshots"][-1]["as_of"]}','独立交易日历含基期；每个点滚动五个交易日'],['可算行业窗口',f'{sum(s["included_etf_count"]>0 for s in industry["snapshots"])}/{len(industry["snapshots"])}',f'首窗{industry["snapshots"][0]["included_etf_count"]}只，最近可算{current["included_etf_count"]}只，不保证样本每日相同'],['历史报告',f'{len(plan["target_codes"])}只候选、{len(plan["records"])}份计划、{len(holdings["holdings_records"])}份接受',f'可用ETF{len({r["etf_code"] for r in holdings["holdings_records"]})}只；季报常仅前十大'],['报告隔离',f'{sum(e["error"].startswith("non_mainland_") for e in holdings["errors"])}份境外持仓专表；{sum(not e["error"].startswith("non_mainland_") for e in holdings["errors"])}份其他待核；{len(plan["errors"])}项采集问题','“报告份数”不等于“ETF只数”；缺报告不推断停牌'],['历史指数权重',f'{weights["index_count"]}个指数、{weights["snapshot_count"]}个快照；{weights["first_date"]}—{weights["last_date"]}',f'主要月末／调样日，不是全年逐日；接口错误{weights["source_errors"]}项'],['申万行情',f'{len(prices["records"])}个行业、{sum(len(p["prices"]) for p in prices["records"])}条','补回203条；10月15日仍缺31条'],['严格逐日PIT',f'0/{len(industry["snapshots"])}窗口完整就绪','当前可用代理曲线并非没有结果，但不能改称每日真实权重'],['07:30生产验收','现有审计0/10，未通过','不能用一次手动重算代替连续十交易日生产更新']])
    report.p(f'此前份额库漏掉12月23日，已改用独立交易日历防止跳日拼窗。本轮按交易日逐日重新采集份额与同日NAV，当前归档至{radar["last_share_date"]}，本报告行业结果使用{day}；具体每日恢复数量和残余缺口见[本轮覆盖扩展审核](INDUSTRY_EXPANSION_AUDIT.md)。指数行情、单ETF资金和行业穿透可能有不同完整度，不能因某一层缺行情就把全部资金判断为不可算。')
    report.table(['样本规模相关口径（'+day+'）','结果'],[['当窗样本／采集候选',f'{current["included_etf_count"]}/{current["candidate_etf_count"]}只'],['输入完整的境内分类参考池',f'{current["reference_complete_domestic_etf_count"]}只'],['样本基期规模覆盖参考池',pct(current['sample_baseline_aum_coverage_pct'])],['样本内部行业已识别规模占比',pct(current['identified_baseline_weight_pct'])],['行业已识别规模覆盖参考池',pct(current['identified_reference_baseline_aum_pct'])],['最老持仓距资金日',f'{current["max_weight_age_calendar_days"]}个自然日；账龄已显示，不称实时权重']])

    report.section('九、统一观察日的计算结果','results')
    report.p(f'以下结果全部使用**{day}**、基期**{current["baseline_date"]}**，五日日期为'+ '、'.join(group_snapshot['dates'][1:])+'。这些是当前本地数据上的计算事实，尚未逐条对照交易所原始文件重新证明所有数值绝对真实。')
    report.table([f'同一{current["included_etf_count"]}只样本的金额分解','亿元'],[['基金整体五日净申赎',yi(total)],['已识别31行业敞口合计',yi(known)],['未知／未披露／非股票净资产等敞口',yi(unknown)],['校验差额（元）',number(total-known-unknown,8)]])
    report.p(f'31行业中，{len(positive)}个为正敞口、{len(negative)}个为负敞口。这是已覆盖样本的估算，不是全市场行业资金，也不是不同账户之间已追踪的搬家路径。')
    report.sub('9.1 全部31行业结果')
    report.table(['行业','申万代码','五日涨跌','五日净敞口／亿元','敞口率','ETF数'],[[r['label'],r['sector_index_code'],pct(r['index_return_pct']),yi(r['flow_cny']),pct(r['flow_ratio_pct']),r['etf_count']] for r in sectors])
    report.p('[下载31行业完整结果CSV](project-review-sector-results.csv)。同一ETF可能贡献多个行业，因此ETF数不能跨行求和当独立基金数。')
    report.sub('9.2 指数组流入与流出靠前者')
    report.table(['方向','指数／代码','五日收益','整体净申赎／亿元','整体流入率','成员ETF'],[[direction,g['index_name']+' '+g['index_provider']+':'+g['index_code'],pct(g['index_return_pct']),yi(g['net_flow_cny']),pct(g['flow_ratio_pct']),g['member_count']] for direction,rows in [('流入前五',groups[:5]),('流出前五',list(reversed(groups[-5:])))] for g in rows])
    report.p(f'该日{group_snapshot["complete_groups"]}/{len(group_snapshot["groups"])}个当前映射指数组输入完整。[下载全部可算指数组CSV](project-review-index-results.csv)。名单含宽基、行业、主题及已纳入的跨境标的，不是只有31个行业指数。')
    report.sub('9.3 单只ETF金额靠前者')
    report.table(['方向','ETF／代码','五日净申赎／亿元','流入率','拆分调整NAV涨跌'],[[direction,etfs['meta'][r[0]]['name']+' '+r[0],yi(r[1]),pct(r[4]),pct(r[5])] for direction,rows in [('流入前三',funds[:3]),('流出前三',list(reversed(funds[-3:])))] for r in rows])
    report.p(f'该日股票相关计算池有{len(fund_snapshot["rows"])}只可算，另{len(fund_snapshot["missing"])}条当窗缺口；其余元数据条目可能基期未满足或已退市，不把差额全部叫抓取失败。[下载单ETF完整结果CSV](project-review-etf-results.csv)。ETF表、指数表、行业表是同一批或部分重叠基金的不同观察层级，金额不能相加。')
    report.sub('9.4 电子行业为什么值得继续查，而不是直接编原因')
    electronic=next(r for r in sectors if r['label']=='电子');bank=next(r for r in sectors if r['label']=='银行');auto=next(r for r in sectors if r['label']=='汽车')
    report.p(f'电子行业指数五日{pct(electronic["index_return_pct"])}，已覆盖ETF电子敞口{yi(electronic["flow_cny"])}亿元、流入率{pct(electronic["flow_ratio_pct"])}，可描述为“下跌期间仍有正净申购敞口”。银行指数{pct(bank["index_return_pct"])}、敞口{yi(bank["flow_cny"])}亿元；汽车敞口{yi(auto["flow_cny"])}亿元。不能因此断言汽车资金流入了电子。')
    report.table(['电子正贡献前五ETF','贡献电子敞口／亿元','该ETF整体申赎／亿元'],[[r['etf_name']+' '+r['etf_code'],yi(r['electronic_exposure_cny']),yi(r['total_etf_flow_cny'])] for r in contributors[:5]])
    report.p(f'研究用集中度：前五ETF正贡献合计÷全部ETF对电子的正贡献合计={pct(concentration)}；分母不用净敞口，避免正负抵消。此集中度是本报告新增的描述汇总，不是资金原因识别模型。贡献名单同时含科创板宽基和细分产品，因此下一步应区分“宽基创建带来的电子敞口”与“细分行业ETF需求”，而非一概写成行业主动买入。')
    report.sub('9.5 一个真实ETF的逐日复算')
    report.p(f'取{etfs["meta"][example_code]["name"]}（{example_code}），所有行均来自当前SQLite，不是模拟。份额主表以亿份显示以便阅读；[下载原始精度逐日CSV](project-review-worked-etf.csv)可查看份额、NAV及来源。')
    report.table(['日期','份额／亿份','单位NAV／元','折算因子','当日净申赎／亿元'],[[r['date'],number(D(r['shares'])/D(10**8),6),number(r['unit_nav_cny'],8),r['split_factor'],yi(r['daily_flow_cny']) if r['daily_flow_cny'] is not None else '基期，不计算流量'] for r in example_rows])
    report.p(f'五个资金日金额合计{yi(example_total)}亿元，与单ETF结果一致。基期用于差分和规模分母，不多算为第六个资金日；显示值有舍入，逐分复核应使用CSV原精度。')
    report.sub('9.6 跨境与黄金：只汇总可算成员，不冒充全部覆盖')
    cross_snap=next(s for s in cross['snapshots'] if s['as_of']==day);cross_meta=cross['crossborder_meta'];cross_groups=defaultdict(lambda:{'total':0,'complete':0,'flow':D(0)})
    for code in cross_snap['crossborder_active_codes']:
        m=cross_meta[code];cross_groups[(m['label'],m['asset_class'])]['total']+=1
    for row in cross_snap['crossborder_rows']:
        key=(row['label'],row['asset_class']);cross_groups[key]['complete']+=1;cross_groups[key]['flow']+=D(str(row['flow_cny']))
    report.table(['暂定方向','资产','可算／当日分类池','同窗口申赎／亿元'],[[label,asset,f'{values["complete"]}/{values["total"]}',yi(values['flow']) if values['complete'] else '—'] for (label,asset),values in sorted(cross_groups.items())])
    report.p('这些方向依据公开跟踪标的及基金资料暂定，不是全市场跨境ETF名录的完整证明；黄金股票未必投资境外，黄金现货是商品，不因名字有黄金就归跨境。表中为境内ETF同日NAV口径申赎，不是海外当地五日收益或资本跨境流动统计，不能与行业或指数组金额再相加。')

    report.section('十、如何据此准备归因分析','attribution')
    report.p('目前已有的是可核验数字事实和规则摘要，没有已接通的大模型新闻归因。现有build_attribution.py也未把新行业历史样本自动改写成因果分析；本报告另生成统一观察日的结构化事实包供后续使用。')
    report.table(['可直接写的事实','尚不能直接写的原因','下一步查证'],[['电子等行业的收益、申赎敞口及ETF贡献（以本报告当日结果表为准）','投资者抄底、国家队买入、政策利好导致流入','核对主要ETF当日份额公告、申赎／额度安排、同期政策与公司新闻，区分宽基和细分基金贡献'],['银行等行业价格与申赎的同向或背离情况（按当日表判断）','资金确认银行行情将持续上涨','比较连续非重叠期间、样本稳定性、基金贡献集中度及分红调整；不以象限标签做预测'],['各行业的正负敞口同时出现','同一笔钱从汽车搬到电子','仅有净申赎无法识别账户或资金路径；需要额外资金主体证据，通常只能写“同时出现”'],['未知敞口较大、持仓权重存在账龄','未知部分都是现金，或已识别部分代表整个市场','优先补完整历史持仓；检查结果对权重账龄、样本和季度切换的敏感性'],['跨境某方向申赎为正或负','当日资本净流出／回流、人民币贬值导致资金外逃','核对海外交易日、币种、NAV披露时刻、折溢价和申赎状态，补当日有来源的解释材料']])
    report.code('未来每日归因输出应固定为：\n1. 观察日、五日窗口、数据版本、使用口径及覆盖限制\n2. 行业／指数／ETF数字事实，金额、比率、贡献者及来源文件定位\n3. 原因假设，使用“可能／与…同时发生”，与事实分栏\n4. 对应公告／新闻的原始URL、发布时间、事件日期和摘要\n5. 反例与不确定性：未知敞口、持仓账龄、申赎限制、数据修订\n没有证据的原因留空，不让模型补故事。')
    report.p('[下载归因数字输入JSON](project-review-attribution-input.json)：包含统一日期、全部行业结果、指数组与ETF前后十名、电子贡献者和输入文件SHA256。其news_evidence为空、causal_claims_verified=false，防止把未做的新闻归因当作已有结论。新闻或公告将来应按被解释窗口选择，不以报告生成日的新消息倒解释旧观察日。')

    report.section('十一、验证到了什么程度','verification')
    verification=[]
    for filename,label in [('two-view-verification.json','跨层级与价格'),('disclosed-industry-verification.json','年度行业现金复算'),('historical-report-industry-verification.json','报告期截面复算'),('industry-drilldown-verification.json','下钻守恒'),('archive-weight-verification.json','归档权重检查')]:
        data=read(filename)
        if filename=='two-view-verification.json':description=f'{data["calendar_windows_checked"]}个日历窗口；{data["index_groups_reconciled"]}个指数组对单ETF合计；金额最大差{data["max_index_vs_etf_error_cny"]}元；复算{data["sector_returns_recomputed"]}个行业收益'
        elif filename=='disclosed-industry-verification.json':description=f'{data["fund_windows_checked"]}个基金窗口逐日金额对原始SQLite，最大差{data["daily_cash_error_cny"]}元；未用披露前报告，未知未归一化'
        elif filename=='historical-report-industry-verification.json':description=f'{data["reports_checked"]}份报告；{data["fund_windows_raw_db_checked"]}个报告期基金窗口复算；行业金额最大差{data["max_sector_cash_error_cny"]}元'
        elif filename=='industry-drilldown-verification.json':description=f'{data["unique_fund_windows"]}个唯一基金窗口、{data["sector_edges"]}条行业边；金额和基期规模最大差{data["max_reconciliation_error_cny"]}元，无重复基金窗口'
        else:description=f'{data["historical_snapshots_checked"]}份快照、{data["raw_constituent_rows"]}条成分记录；原始Excel抽查{data["original_xls_samples_passed"]}份通过；不延填日期、不归一化'
        verification.append([label,'`'+filename+'`',description])
    report.table(['检查','结果文件','实际结果'],verification)
    report.p('真实Chrome检查本地主网页的三个视角、默认行业页、统一观察日、行业→指数→ETF下钻、悬停和返回全池；不是最小DOM测试。缺失分支使用隔离测试页中的临时夹具，随即恢复，不修改交付数据。此前静态包的分片校验仅是过去部署准备记录，不代表本轮数据已打包或发布；本轮暂不上传GitHub，也未验证公网或其他设备联网访问。')
    report.p('金额复算差为0说明本地算法、数据匹配和分配对账一致，**不证明所有上游披露没有错误、所有公告已覆盖、历史权重等于当日真实持仓，或原因推断正确**。归档权重原Excel抽查仅两份，不能写成所有快照都与官方原文件独立核验。')

    report.section('十二、剩余工作与上线边界','remaining')
    report.bullets([f'扩大行业历史持仓样本与完整股票表，优先提升实际行业识别覆盖；当前{pct(current["sample_baseline_aum_coverage_pct"])}的样本规模覆盖不等于已识别全部行业。',
        f'{ledger["status_counts"].get("pending",0)}只当前映射继续按需要核实，历史权重归档尚有{weights["requested_index_count"]-weights["index_count"]}个请求未取得窗口内合格快照；拿不到就保留原因，不以当前权重倒填。历史逐日权重、跟踪关系有效期和原始披露／修订仍需补证。',
        '完善跨境当地日历、本币与人民币收益、NAV原始披露时间、折溢价和暂停申赎状态；暂不能说这四项已全面接通。',
        '模型可以辅助提议映射和写摘要，但当前核实结果不应描述为“大模型已完成上千ETF自动归类”；可溯证的规则／目录／公告核验仍是基础。',
        '每日增量、关键事件生效处理与补数入口已实现；下一步接云端无人值守、运行监控与连续十交易日07:30验收。本机任务已撤销，不能说本地或云端定时更新已运行。跨境正式NAV滞后时应分层发布。',
        'dist/已准备静态包及手动Pages模板；Pages不会替项目自动采集数据，未来云端日更要另做存储、调度和补数。尚未创建远程仓库或发布。'])

    report.section('十三、首次接手者怎样打开、复核与继续','handoff')
    report.table(['入口／文件','用途'],[['`real-radar.html`','双击打开主网页，默认最近可算行业视角；选择日期后可查三个层级'],['`backend/history.sqlite`','规范化份额、NAV及部分指数点位；不要将其直接上传静态仓库'],['`backend/etf-index-sector-ledger.json`','当前关系及状态、证据；不能等同历史有效期已审定'],['`backend/disclosed-industry-history.json`','年度主行业结果与覆盖；本报告主要结果来源'],['`backend/disclosed-industry-trace.json`','逐ETF逐资金日的报告选择、申赎、权重和账龄'],['`backend/industry-drilldown.json`','同一资金结果的ETF—行业边，保证下钻可对账'],['`backend/historical-report-industry.json`','报告经济日、披露日、基金身份、持仓和隔离原因'],['`backend/sw-industry-price-history.json`','申万行情与精确日期的补源记录'],['`backend/archived-index-weights.json`','历史快照原响应线索；不将月末值当逐日'],['`reports/`、`data/generated/`','报告／CSV和网页生成数据；请区分报告日期及观察日期'],['`dist/README.md`','后续静态部署步骤；本地原证据保留不删除']])
    report.p('本报告可由`python backend/build_project_review.py`重新生成，不联网、不重跑行情计算、不改源数据。若要重算，应先理解各脚本的输入依赖；不要直接手改生成JS来修数字。报告依据的文件版本、大小和SHA256见归因数字包的data_provenance，可据此追溯本次结论。')
    report.p('专题追溯：[最新补采](SUPPLEMENT_PROGRESS_2026-12-29.md) · [每日增量与公告](DAILY_INCREMENTAL_EVENT_AUDIT.md) · [三个视角与下钻](THREE_VIEW_NAVIGATION_AUDIT.md) · [历史代理方法](DISCLOSED_INDUSTRY_HISTORY.md) · [剩余映射](REMAINING_MAPPING_AUDIT.md) · [归档权重](ARCHIVED_WEIGHT_COVERAGE.md) · [跨境边界](CROSSBORDER_CALCULATION_BOUNDARIES.md) · [更新验收](UPDATE_SLA_REPORT.md)。')
    report.save()
    (ROOT/'project-review-facts.json').write_text(json.dumps({'generated_at_beijing':generated,'database':database,'nav_sources':dict(nav_sources),'share_nav_matched':matched,'summary':{k:v for k,v in facts.items() if k not in ['data_provenance','sector_results','top_index_inflows','top_index_outflows','top_etf_inflows','top_etf_outflows','electronics_top_contributors']}},ensure_ascii=False,indent=2),encoding='utf8')
    print({'report':'PROJECT_REVIEW.md','chapters':len(report.toc),'as_of':day,'industry_sample':current['included_etf_count'],'sector_known_yi':yi(known),'unknown_yi':yi(unknown),'facts_packet':'project-review-attribution-input.json'})
if __name__=='__main__':
    if (ROOT/'latest-industry-estimate.json').exists():
        from report_latest_strategy import main
        main()
    else:build()
