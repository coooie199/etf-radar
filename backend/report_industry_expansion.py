"""Current collection, parser, unknown exposure and recent-day recovery audit."""
import csv,json,re,sqlite3
from collections import Counter,defaultdict
from datetime import datetime,timezone
from decimal import Decimal as D
from pathlib import Path
ROOT=Path(__file__).resolve().parent
REPORTS=ROOT.parent/'reports'
def read(name):return json.loads((ROOT/name).read_text(encoding='utf8'))
def export(name,rows):
    if not rows:return
    with (REPORTS/name).open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
def main():
    plan=read('historical-holdings/report-plan.json');history=read('historical-report-industry.json')
    primary=read('disclosed-industry-history.json');radar=read('rolling-radar-5d.json')
    ledger=read('etf-index-sector-ledger.json');roster={r['code']:r for r in read('universe.json')['universe']}
    usable=[s for s in primary['snapshots'] if s['included_etf_count']]
    last=usable[-1];latest=primary['snapshots'][-1]
    accepted=defaultdict(list);outside=defaultdict(list);pending=defaultdict(list)
    for r in history['holdings_records']:accepted[r['etf_code']].append(r)
    for r in history['errors']:(outside if r['error'].startswith('non_mainland') else pending)[r['etf_code']].append(r)
    accepted_fund_count=sum(bool(v) for v in accepted.values())
    missing={r['etf_code']:r['reason'] for r in last['missing']};fund_rows=[]
    for code in plan['target_codes']:
        meta=roster.get(code,{});listed=meta.get('official_listing_date')
        status='accepted_holdings' if accepted[code] else 'foreign_holdings_outside_SW31' if outside[code] and not pending[code] else 'parser_validation_pending' if pending[code] else 'no_target_period_report'
        note=''
        if status=='no_target_period_report':
            note='上市日晚于最近报告期；尚无该上市阶段季报是可能原因，仍需后续报告确认' if listed and listed>'2026-09-30' else '缓存公告目录无目标期报告；不据此推断停牌或退市'
        fund_rows.append({'etf_code':code,'etf_name':meta.get('name',''),'official_listing_date':listed or '',
            'accepted_reports':len(accepted[code]),'foreign_only_reports':len(outside[code]),'parser_pending_reports':len(pending[code]),
            'report_status':status,'observation_date':last['as_of'],'included_in_window':code in last['included_etf_codes'],
            'window_exclusion_reason':missing.get(code,''),'note':note})
    export('industry-report-fund-coverage.csv',fund_rows)
    unresolved=[]
    for r in history['holdings_records']:
        for s in r['constituents']:
            if s['sector']:continue
            reason='no_unique_effective_SW2021_interval'
            if not s['identity_name_confirmed']:
                reason='stock_name_identity_unconfirmed'
                if re.search(r'\s+[\d,]+',s['stock_name']):reason='wrapped_name_contains_numeric_column_needs_pdf_review'
                elif len(re.sub(r'\s+','',s['stock_name']))<=1:reason='short_name_fragment_needs_pdf_review'
            unresolved.append({'etf_code':r['etf_code'],'economic_date':r['economic_date'],'document_id':r['document_id'],
                'stock_code':s['stock_code'],'stock_name':s['stock_name'],'net_asset_weight_pct':s['net_asset_weight_pct'],
                'reason':reason,
                'source':r['source']})
    export('industry-unresolved-stock-holdings.csv',unresolved)
    archive=read('archive-weight-coverage.json')
    recovery=read('recent-history-update.json') if (ROOT/'recent-history-update.json').exists() else {'dates':[]}
    db=sqlite3.connect(ROOT/'history.sqlite');daily=[]
    for day in recovery['dates']:
        share=db.execute('select count(*) from shares where date=?',(day,)).fetchone()[0]
        nav=db.execute('select count(*) from shares s join nav n on n.code=s.code and n.date=s.date where s.date=?',(day,)).fetchone()[0]
        snap=next((s for s in radar['snapshots'] if s['as_of']==day),None)
        sector=next((s for s in primary['snapshots'] if s['as_of']==day),None)
        daily.append({'date':day,'share_records':share,'matched_same_day_nav':nav,'missing_nav':share-nav,
            'complete_index_groups':snap['complete_groups'] if snap else None,'total_index_groups':len(snap['groups']) if snap else None,
            'industry_included_etfs':sector['included_etf_count'] if sector else None})
    db.close();export('industry-recent-day-recovery.csv',daily)
    input_gaps=[]
    nav_pending=read('nav-pending-audit.json')
    for row in nav_pending['records']:
        input_gaps.append({'observation_date':nav_pending['as_of'],'entity_type':'ETF_NAV','code':row['code'],
            'name':roster.get(row['code'],{}).get('name',''),'reason':row['status'],
            'last_valid_nav_date':row['last_nav_date'] or '',
            'member_codes':'','available_members':'','total_members':'',
            'note':'仅按基金类型和日期规则判断待披露；没有公告证据不认定停牌／清算',
            'source':row.get('overseas_profile_evidence') or ''})
    for group in radar['snapshots'][-1]['groups']:
        if group['complete']:continue
        input_gaps.append({'observation_date':radar['snapshots'][-1]['as_of'],'entity_type':'INDEX_QUADRANT',
            'code':group['index_provider']+':'+group['index_code'],'name':group['index_name'],
            'reason':';'.join(group['missing_reasons']),'last_valid_nav_date':'',
            'member_codes':','.join(group['member_codes']),'available_members':group['computed_members'],
            'total_members':group['member_count'],
            'note':'仅缺指数端点时，ETF申赎仍可在单ETF及行业视角计算；不能计算指数五日收益和四象限位置',
            'source':'https://www.csindex.com.cn/' if group['index_provider']=='CSI' else 'https://www.cnindex.com.cn/'})
    export('industry-latest-input-gaps.csv',input_gaps)
    parts=last.get('unknown_breakdown',{})
    labels={'reported_foreign_holdings':'明确披露的境外持仓（不强塞A股行业）','reported_stock_industry_unresolved':'已披露股票，但身份／行业有效区间尚未确认','undisclosed_other_assets_and_rounding':'未披露持仓、其他净资产（含负债）、未完整识别境外行及尾差'}
    check_flow=sum((D(v['flow_cny']) for v in parts.values()),D(0))-D(last['unknown_flow_cny'])
    check_base=sum((D(v['baseline_aum_cny']) for v in parts.values()),D(0))-D(last['unknown_baseline_aum_cny'])
    if abs(check_flow)>D('.01') or abs(check_base)>D('.01'):raise ValueError('Unknown reason amounts do not reconcile')
    outside_count=sum(len(v) for v in outside.values());pending_count=sum(len(v) for v in pending.values())
    facts={'generated_at_utc':datetime.now(timezone.utc).isoformat(),'target_etfs':len(plan['target_codes']),
        'planned_reports':len(plan['records']),'accepted_reports':len(history['holdings_records']),'accepted_etfs':accepted_fund_count,
        'foreign_only_reports':outside_count,'parser_pending_reports':pending_count,'collection_issues':len(plan['errors']),
        'candidate_status_counts':dict(Counter(r['report_status'] for r in fund_rows)),
        'latest_observation':latest['as_of'],'latest_usable':last['as_of'],'included_etfs':last['included_etf_count'],
        'sample_aum_coverage_pct':last['sample_baseline_aum_coverage_pct'],'identified_sample_aum_pct':last['identified_baseline_weight_pct'],
        'identified_reference_aum_pct':last['identified_reference_baseline_aum_pct'],'unknown_breakdown':parts,
        'recent_dates':daily,'no_current_weight_backfill':True,'not_strict_daily_actual_weights':True}
    (ROOT/'industry-expansion-audit.json').write_text(json.dumps(facts,ensure_ascii=False,indent=2),encoding='utf8')
    lines=['# 行业历史覆盖扩展、解析与近期补采审核','',f'生成时间：{facts["generated_at_utc"]}。市场归档至{latest["as_of"]}，最近可算行业日{last["as_of"]}。','',
        '## 结论','',f'- 台账共{ledger["count"]}个ETF代码，不等于全部都应进入A股行业穿透。本批采集候选{len(plan["target_codes"])}只，保留旧证据并扩大到现有境内候选；当前市场筛选不等于历史全市场有效名录。',
        f'- {len(plan["records"])}份计划报告中，{len(history["holdings_records"])}份接受，涉及{accepted_fund_count}只ETF；{outside_count}份为境外持仓专表；{pending_count}份仍待解析／质量核验。报告份数与ETF只数不可混用。',
        f'- 最近可算日{last["as_of"]}纳入{last["included_etf_count"]}只ETF，首窗{usable[0]["included_etf_count"]}只；{len(usable)}/{len(primary["snapshots"])}个窗口有部分样本结果。上轮最近可算样本345只仅是历史阶段数字，不代表全市场。',
        f'- 样本基期规模占参考池{D(last["sample_baseline_aum_coverage_pct"]):.2f}%；样本内部行业识别{D(last["identified_baseline_weight_pct"]):.2f}%；实际穿透占参考池规模{D(last["identified_reference_baseline_aum_pct"]):.2f}%。参考池是现有境内分类且输入完整的基金，不是历史全市场。','',
        '## 解析修复及境外隔离','',
        '修复无编号股票表标题、分页符、跨行金额及数量、指数／积极投资子表序号重启。仅在股票身份与末列净资产权重清楚、行数及总权重可校验时纳入；金额或数量不清保留NULL，资金公式从交易所份额和同日NAV独立计算。未将模糊字段猜成数字。',
        '另修复公告标题“2026年度第3季度”“年度中期”“半年度”等格式的报告期识别；这些标题未匹配不代表基金没有披露。补采后重新选择该日之前已披露的最近报告，并更新账龄。',
        '整份报告不再隔离，不等于所有股票名称均已复原。部分行仍有跨行名称片段、名称更改或行业有效区间不明确；这些股票权重继续留在未知敞口，逐行原因另列，不与境外持仓混称解析失败。',
        '港股4／5位代码、带HK后缀的境外权益专表独立识别；有A股和港股混合持仓的报告只分配已验证A股行，境外部分单列。没有报告不能推断停牌，需另有公告证据。',
        '股票身份除申万证券名称外，还联查已归档境内指数历史快照的精确代码与名称证据，并统一证券标识后缀；不做模糊更名推断。历史名称证据不是行业权重，不会将该快照权重移植到基金报告或其他日期；原始更名有效期仍不是完全审定的PIT。',
        '个别年／半年报的逐股净资产权重加总略超100%，须按原报告资产负债表的股票市值与净资产复核，允许每行两位小数的理论舍入误差。负债或舍入可能产生负的其他净资产／尾差，保留有符号残余，不机械归一化。',
        f'采集问题{len(plan["errors"])}项，分类：`{dict(Counter(e["error"] for e in plan["errors"]))}`。',
        '候选逐只状态见[industry-report-fund-coverage.csv](industry-report-fund-coverage.csv)；被排除报告见[industry-report-exclusions.csv](industry-report-exclusions.csv)。','',
        '## 未知敞口是什么','', '| 原因 | 五日敞口（亿元，有符号） | 基期规模（亿元） |','|---|---:|---:|']
    for key,value in parts.items():lines.append(f'| {labels[key]} | {D(value["flow_cny"])/10**8:.6f} | {D(value["baseline_aum_cny"])/10**8:.6f} |')
    lines += ['', '各原因金额之和与主表未知金额相符，复核差额不超过0.01元。正负流量可能相抵，不应将净流量比例当作数据完整率；用基期规模衡量覆盖。未披露持仓及其他净资产不能直接称作解析失败。',
        f'接受报告中尚未确认行业的股票行{len(unresolved)}条（跨多期、多ETF重复出现，不等于独立股票数），详见[industry-unresolved-stock-holdings.csv](industry-unresolved-stock-holdings.csv)。','',
        '## 近期经济日期恢复','', '| 日期 | 份额记录 | 同日NAV匹配 | 缺NAV | 完整指数组 | 行业样本ETF |','|---|---:|---:|---:|---:|---:|']
    for row in daily:lines.append(f'| {row["date"]} | {row["share_records"]} | {row["matched_same_day_nav"]} | {row["missing_nav"]} | {row["complete_index_groups"]}/{row["total_index_groups"]} | {row["industry_included_etfs"]} |')
    lines += ['', '采集按真实交易日逐日补回，份额、NAV按代码及经济日期严格相等匹配；只取日终单位净值，未用昨日NAV、IOPV或市场价格填缺。补采结果与日志保存在backend/recent-history-update.json和backend/update-logs/。',
        '官方PCF只接受其明确记载的前交易日NAV日期，不能查询到目标历史日时由东方财富同日单位净值补充；不存在用当前PCF倒填旧日期。','',
        f'最新日NAV缺口按现有资料规则分类：`{dict(Counter(r["status"] for r in nav_pending["records"]))}`。待披露不是已证实的法定截止时间；需复核项也不能直接认定停牌。',
        '本轮近期中证行情请求遇到HTTP403，达到连续错误阈值后停止该批请求；不得据此写成指数不存在。国证近期行情已取回。具体不能计算四象限的指数、其可算ETF成员数，以及缺NAV基金名单见[industry-latest-input-gaps.csv](industry-latest-input-gaps.csv)。例如中证500当前成员份额和NAV可算，缺指数端点时仍不能确定X轴位置；不会阻断这些ETF的行业穿透。','',
        '## 历史指数权重与计算边界','',f'续采后{archive["index_count"]}个指数、{archive["snapshot_count"]}个快照、{archive["source_errors"]}项接口错误；{archive["requested_index_count"]-archive["index_count"]}个请求未有合格窗口内快照。多数为月末／调样日，尚不是逐日真实权重。',
        '行业计算使用资金日之前已披露的历史基金报告，按股票当日有效申万区间拆分，不使用当前持仓倒填；季报前十大不放大至100%，未校正持仓漂移，不宣称严格每日实际持仓。',
        '网页默认行业，行业／指数／ETF共享日期并可下钻。行业敞口不等于股票成交，不证明同一笔资金从某行业转移到另一行业。暂不进行GitHub上传。','',
        '[项目全景与公式](PROJECT_REVIEW.md) · [行业逐日结果](industry-disclosed-history.csv) · [逐窗口纳入原因](industry-etf-window-coverage.csv) · [与参考站口径对照](REFERENCE_METHOD_BOUNDARIES.md)','']
    (REPORTS/'INDUSTRY_EXPANSION_AUDIT.md').write_text('\n'.join(lines),encoding='utf8')
    print(json.dumps(facts,ensure_ascii=False))
if __name__=='__main__':main()
