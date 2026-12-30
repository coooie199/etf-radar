"""Explain every unresolved identity and audit daily-weight availability honestly."""
import csv,json,re,sqlite3
from collections import Counter,defaultdict
from pathlib import Path
from build_hsi_relationships import compact
ROOT=Path(__file__).resolve().parent

def main():
    read=lambda n:json.loads((ROOT/n).read_text(encoding='utf8'))
    ledger=read('etf-index-sector-ledger.json');evidence=read('remaining-mapping-evidence.json')
    db=sqlite3.connect(ROOT/'history.sqlite')
    shares=dict(db.execute('select code,max(date) from shares group by code'));nav=dict(db.execute('select code,max(date) from nav group by code'));db.close()
    selected=defaultdict(list)
    for item in evidence['selected']:selected[item['etf_code']].append(item['document'])
    rows=[]
    for fund in ledger['records']:
        if fund['verification_status']!='pending':continue
        code=fund['etf_code'];name=fund.get('index_name') or '';kind=fund.get('fund_type') or ''
        if 'MSCI' in name.upper():reason='MSCI正式标识及币种／收益变体尚未完成提供方交叉核实；官方页面实测返回Challenge Validation，不用搜索摘要代替正式目录'
        elif '标普' in name or '标准普尔' in name or 'S&P' in name.upper():reason='标普道琼斯正式代号及币种／收益版本待核实；官方产品目录和方法文件本次请求403，不能套用已核实的标普500代号'
        elif '固收' in kind:reason='债券指数需确认提供方正式代码、期限及全价／净价／财富口径；现有同名证据不足以确认同一指数'
        elif '其他' in kind:reason='商品实际合约／定价基准待核实，非申万股票指数；黄金现货、上海金集中定价与期货指数不能混用'
        elif '恒生' in name:reason='已取得的恒生目录与发行人跟踪名称尚无唯一一致对应，需排查名称版本／更名及有效期'
        else:reason='境外／其他指数正式代号和收益版本尚未完成提供方与发行人双重核实；不按相似名称或行情软件代号猜测'
        documents=[];candidates=set();name_confirmed=False
        for doc in selected[code]:
            path=ROOT/'announcement-evidence/documents'/(doc['ID']+'.txt')
            if not path.exists():continue
            text=compact(path.read_text(encoding='utf8'));found=bool(compact(name) and compact(name) in text)
            name_confirmed|=found
            candidates.update(re.findall(r'指数代码[:：]?([A-Z][A-Z0-9.]{2,15}|\d{6})(?!\d)',text))
            documents.append({'document_id':doc['ID'],'published_date':doc['PUBLISHDATE'][:10],
                              'source':f'https://pdf.dfcfw.com/pdf/H2_{doc["ID"]}_1.pdf','exact_tracking_name_found':found})
        rows.append({'etf_code':code,'name':fund['name'],'tracking_name':name,'fund_type':kind,
                     'reason_zh':reason,'issuer_tracking_name_found':name_confirmed,
                     'issuer_code_candidates_not_verified':sorted(candidates),'documents':documents,
                     'last_shares_date':shares.get(code),'last_nav_date':nav.get(code),
                     'trading_suspension_status':'not_inferred_from_missing_mapping',
                     'note':'名称已披露与正式代码／价格序列已核实是不同层次；候选代码不自动入计算。'})
    out={'records':rows,'pending_count':len(rows),'reason_counts':dict(Counter(r['reason_zh'] for r in rows)),
         'fresh_issuer_collection':{'requested':len(evidence['requested_codes']),'errors':evidence['errors']}}
    (ROOT/'remaining-mapping-audit.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    reports=ROOT.parent/'reports'
    fields=['etf_code','name','tracking_name','fund_type','reason_zh','issuer_tracking_name_found','last_shares_date','last_nav_date','trading_suspension_status']
    with (reports/'mapping-remaining-reasons.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');writer.writeheader();writer.writerows(rows)
    lines=['# 剩余ETF映射逐只审核','',f'当前仍有{len(rows)}只待核实。它们不是被认定停牌：本轮已对{len(evidence["requested_codes"])}只当时未核实ETF刷新发行人法律文件目录，选取{len(evidence["selected"])}份材料，采集错误{len(evidence["errors"])}项。',
           '此前新增9条FTSE官方产品关系、2条恒生关系、2条中证发行人补证关系，80→67；本轮DAX两只、CAC40一只补证，67→64；这只是当前关联证据，不代表全年映射有效期已审定。',
           '特别是512970：发行人明确写931000，中证目录存在该指数，但产品表／ifTracked标记未同步。保留差异，以发行人明确跟踪披露核实当前关系，不由目录空表推断停牌或退市。',
           '', '## 不能直接入库的原因','']
    lines += [f'- {reason}：{count}只。' for reason,count in out['reason_counts'].items()]
    lines += ['', 'MSCI网页挑战响应保存在`mapping-evidence/global-indices/735577.html`；并非取得了可核验的正式目录。下述“未完成”是目前证据不足，不宣称市场永远无此数据。已知名称、发行人候选代码、正式提供方代码及币种／收益版本不能互相冒充。',
              '', '| ETF | 披露的跟踪标的 | 发行人原文含该名称 | 最新份额日 | 原因与证据 |','|---|---|---|---|---|']
    for r in rows:
        source='；'.join(f'[文件{d["document_id"]}]({d["source"]})' for d in r['documents'])
        lines.append(f'| {r["etf_code"]} {r["name"]} | {r["tracking_name"]} | {"是" if r["issuer_tracking_name_found"] else "需核别名或基准表述"} | {r["last_shares_date"] or "未取得"} | {r["reason_zh"]}；{source} |')
    lines+=['','[下载逐只原因CSV](mapping-remaining-reasons.csv)。网页映射表同步显示这些原因。原始材料及未证实候选代码完整保存在`remaining-mapping-audit.json`，不会用猜测值补齐。','']
    (reports/'REMAINING_MAPPING_AUDIT.md').write_text('\n'.join(lines),encoding='utf8')
    radar=read('rolling-radar-5d.json')['snapshots'];weight_records=read('sw-industry-exposure.json')['records']
    source_dates={r['provider']+':'+r['index_code']:set(r['weight_dates']) for r in weight_records}
    historic=read('historical-report-industry.json');report_dates={s['as_of'] for s in historic['snapshots']}
    daily=[]
    for snapshot in radar:
        required=set(snapshot['dates'][1:])
        covered=[code for code,dates in source_dates.items() if required.issubset(dates)]
        daily.append({'as_of':snapshot['as_of'],'required_flow_dates':sorted(required),'index_groups_with_all_five_weight_dates':covered,
                      'strict_daily_pit_ready':False,'reason':'daily_weights_and_historical_mapping_release_visibility_not_complete',
                      'report_period_retrospective_snapshot':snapshot['as_of'] in report_dates})
    coverage={'observations':len(daily),'range':[radar[0]['as_of'],radar[-1]['as_of']],
              'strict_daily_pit_ready_windows':sum(r['strict_daily_pit_ready'] for r in daily),
              'report_period_points':len(report_dates),'available_index_weight_economic_dates':sorted(set().union(*source_dates.values())),
              'daily':daily,'note':'Input readiness only: report-period holdings are not daily weights, and economic-date data do not establish original publication availability.'}
    archive_path=ROOT/'archive-weight-coverage.json'
    if archive_path.exists():
        archive=read(archive_path.name)
        coverage['third_party_archive']={k:v for k,v in archive.items() if k!='records'}
    (ROOT/'daily-industry-readiness.json').write_text(json.dumps(coverage,ensure_ascii=False,indent=2),encoding='utf8')
    (ROOT.parent/'data/generated/daily-industry-readiness.js').write_text('window.DAILY_INDUSTRY_READINESS='+json.dumps(coverage,ensure_ascii=False,separators=(',',':'))+';',encoding='utf8')
    text=['# 一年逐交易日行业权重：就绪审核','',f'范围：{coverage["range"][0]}至{coverage["range"][1]}，共{coverage["observations"]}个五交易日窗口。严格逐日PIT行业窗口就绪{coverage["strict_daily_pit_ready_windows"]}个；报告期末事后回溯点{coverage["report_period_points"]}个，二者分开。',
          '', '## 为何不能把现有数据画成完整每日曲线','',
          '- 当前已取得的中证／国证权重经济日期仅有'+ '、'.join(coverage['available_index_weight_economic_dates'])+'，不足以覆盖每个申赎日的真实权重。',
          '- 国证历史日期接口实测忽略请求月份、返回当前日期；已拒绝将它写入被请求历史日。',
          '- 财报是真实历史持仓，但按季／半年披露，且晚于经济日；前十大不等于完整持仓。严格逐日PIT口径不向中间日期延用；另行标注的滞后持仓代理才在已披露后冻结使用。',
          '- [Tushare index_weight官方文档](https://tushare.pro/document/2?doc_id=96)明确是月度数据，即使接通也不能直接当作逐日真实权重。',
          '- [MSCI历史成分资料](https://www.msci.com/documents/10199/248121/MSCI_Constituent_History.pdf/a83e75a6-488b-4510-be08-e776dce8b8e7)说明需相应数据许可，并说明月度文件可能无法反映月内权重变化。本机尚无相应授权数据。',
          '- 仅有成员调入／调出日期不能还原每天自由流通股本、权重调整因子、公司行动与临时调样后的真实权重。历史ETF跟踪关系与原始披露可见性仍是独立审核项。',
          '', '本轮将缺口明确落到逐观察日清单`backend/daily-industry-readiness.json`；不以当前权重倒填，不以月度快照伪装每日权重，不把计算框架已建成写成历史数据已补齐。','']
    if archive_path.exists():
        text+=['','## 新补历史归档','',f'另取得{archive["index_count"]}个指数、{archive["snapshot_count"]}个历史日期快照，范围{archive["first_date"]}至{archive["last_date"]}。这不是每日完整覆盖，且原始披露时间未完备，严格口径仍保持未就绪。[归档覆盖与缺口](ARCHIVED_WEIGHT_COVERAGE.md)。','[另行展示的历史披露持仓参考估算](DISCLOSED_INDUSTRY_HISTORY.md)不替代严格每日权重。','']
    (reports/'DAILY_INDUSTRY_READINESS.md').write_text('\n'.join(text),encoding='utf8')
    print({'pending':len(rows),'daily_windows':len(daily),'strict_daily_ready':coverage['strict_daily_pit_ready_windows'],'report_period_points':len(report_dates)})

if __name__=='__main__':main()
