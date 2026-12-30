"""Report acquired historic holdings, rejected date responses and remaining gaps."""
import csv,json
from collections import Counter
from decimal import Decimal
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def main():
    read=lambda p:json.loads(p.read_text(encoding='utf8'))
    history=read(ROOT/'historical-report-industry.json');ledger=read(ROOT/'etf-index-sector-ledger.json')
    plan=read(ROOT/'historical-holdings/report-plan.json')
    additional=read(ROOT/'additional-provider-relationships.json')
    probe=[]
    for p in sorted((ROOT/'historical-weights').glob('probe-*.json')):
        source=read(p);rows=(source['response'].get('data') or {}).get('rows',[])
        requested=p.stem[-7:];dates=sorted({r['dateStr'] for r in rows})
        valid=bool(rows) and all(d.startswith(requested) for d in dates)
        probe.append({'source':source['url'],'requested_month':requested,'returned_dates':dates,'rows':len(rows),
                      'accepted_as_requested_history':valid,'reason':'date_match' if valid else 'server_ignored_historical_date'})
    for p in sorted((ROOT/'historical-weights').glob('full-date-probe-*.json')):
        source=read(p);rows=(source['response'].get('data') or {}).get('rows',[])
        requested=source['requested_date'];dates=sorted({r['dateStr'] for r in rows})
        valid=bool(rows) and dates==[requested]
        probe.append({'source':source['url'],'requested_month':requested,'returned_dates':dates,'rows':len(rows),
                      'accepted_as_requested_history':valid,'reason':'date_match' if valid else 'server_ignored_historical_date'})
    (ROOT/'historical-weight-source-audit.json').write_text(json.dumps(probe,ensure_ascii=False,indent=2),encoding='utf8')
    rows=[]
    for s in history['snapshots']:
        rows.extend({'economic_date':s['as_of'],'industry':r['label'],'flow_exposure_cny':r['flow_cny'],
                     'etf_count':r['etf_count'],'basis':'retrospective_report_period_snapshot_not_daily_pit'} for r in s['sector_rows'])
        rows.append({'economic_date':s['as_of'],'industry':'未分配净资产与未披露部分','flow_exposure_cny':s['unknown_classification']['flow_cny'],
                     'etf_count':s['input_total']['etf_count'],'basis':'retrospective_report_period_snapshot_not_daily_pit'})
    reports=ROOT.parent/'reports'
    with (reports/'industry-historical-report-periods.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    lines=['# 历史权重与剩余ETF映射：本轮补证审核','',
        f'当前待核实{ledger["status_counts"].get("pending",0)}只。此前89→80→67；本轮新增DAX两只和CAC40一只的官方身份补证，67→64。仅核实当前关系，不把当前映射倒填历史。数据来源权限及费用见SOURCE_ACCESS_COST_AUDIT.md。',
        '新增关系通过发行人文件与指数提供方资料交叉核实。纳斯达克生物科技与日经225使用提供方原始PDF；标普500官方方法文档403，使用标普署名factsheet的可信镜像补证，明确保留镜像下载地址、SHA256与发行人原文证据，不冒充官方域名直采。币种、收益变体和全年映射有效期仍未全量审定，新增关系不自动倒填历史计算池。',
        '', '## 历史成分权重接口实测','',
        '| 请求月份 | 实际返回日期 | 行数 | 处理 |','|---|---|---:|---|']
    lines += [f'| {r["requested_month"]} | {"、".join(r["returned_dates"])} | {r["rows"]} | {"可按请求期使用" if r["accepted_as_requested_history"] else "拒绝作为该历史月份权重"} |' for r in probe]
    lines += ['', '国证download-history本轮实测也仅返回2026-11-30一个快照；不能因函数名称含hist就当作全年历史。已对照AKShare当前实现与官方前端请求参数，保存原始请求、响应与实际经济日期。',
        '[AKShare国证实现](https://github.com/akfamily/akshare/blob/main/akshare/index/index_cni.py)；`backend/historical-weight-source-audit.json`与`backend/historical-weights/`保存验证证据。本机没有可用Tushare／聚宽凭据，未把需授权接口写成已接通。',
        '', '## 已取得的真实历史持仓','',
        f'本批选取{len(plan.get("target_codes",[]))}只ETF补采，获取{len(plan["records"])}份报告；通过身份、经济日期、章节边界、逐行提取完整性、证券去重和权重检查的报告{len(history["holdings_records"])}份，股票持仓{sum(len(r["constituents"]) for r in history["holdings_records"])}条；{len(history["errors"])}份保留原件并隔离，未以漏行后的不完整表计算。候选池基于当前ETF池挑选补采方向，不冒充各历史日的全量在市ETF池；历史金额只使用该报告自己的真实持仓。',
        '这一路径直接使用ETF在对应报告期的真实持仓，不依赖以当前跟踪指数反推历史成分。年报和半年报解析所有股票表；季报仅解析前十大，披露以外的股票、非股票净资产及无法识别的部分保留未分配。权重使用披露的“占基金资产净值比例”，没有把前十大扩大成100%。',
        '', '| 持仓经济日期 | 可算ETF | 已观察行业数 | 披露日期范围 | 守恒差（元） |','|---|---:|---:|---|---:|']
    for s in history['snapshots']:
        pub=sorted(r['published_date'] for r in s['fund_report_details'])
        lines.append(f'| {s["as_of"]} | {s["input_total"]["etf_count"]} | {sum(r["flow_cny"] is not None for r in s["sector_rows"])}/31 | {pub[0]}—{pub[-1]} | {s["conservation_error_cny"]} |')
    lines += ['', '**网页现提供4个报告期末回溯点，可点击查看31行业与未分配部分。这不是一年逐交易日完整PIT曲线。**',
        '每个点为“该期末真实披露持仓权重×同一期末五日ETF净申赎”的事后敞口代理。报告发布晚于经济日；未假装当时即可知道，也没有把它当成五个交易日每天的真实持仓。相邻报告期之间不插值、不前向填充，当前权重不向过去倒填。季度未观察到某行业不代表该行业零流入。',
        '', '## 原3份解析问题修复','',
        '515210的2026-03-31报告、515220的2026-09-30报告是数量跨行，市值仍在证券代码行，被旧正则错当成数量；561010的2025-12-31报告是股票名称落到下一行。现按源文本位置分别恢复数量／市值字段和名称，没有填造权重。三例均有固定证券代码、市值和净资产权重回归检查。原PDF与TXT均保留。',
        '', '## 尚未通过解析的原件','']
    lines += [f'- {r["etf_code"]}，{r["economic_date"]}，{r["document_id"]}：{r["error"]}。' for r in history['errors']]
    lines += ['', '## 逐份可追溯来源','', '| ETF | 经济日期 | 披露日期 | 覆盖 | 股票行数 | 来源 |','|---|---|---|---|---:|---|']
    for r in sorted(history['holdings_records'],key=lambda a:(a['etf_code'],a['economic_date'])):
        lines.append(f'| {r["etf_code"]} | {r["economic_date"]} | {r["published_date"]} | {r["coverage_kind"]} | {len(r["constituents"])} | [发行人报告]({r["source"]}) |')
    round_records=[]
    for filename in ('official-ftse-product-mappings.json','csi-issuer-extensions.json'):
        path=ROOT/filename
        if path.exists():round_records.extend(read(path)['records'])
    hsi_path=ROOT/'official-hsi-relationships.json'
    if hsi_path.exists():round_records.extend(r for r in read(hsi_path)['records'] if r['etf_code'] in ('159740','562220'))
    lines += ['', '## 本轮新增当前指数关系','', '| ETF | 提供方 | 代号 | 指数 | 证据 |','|---|---|---|---|---|']
    lines += [f'| {r["etf_code"]} | {r["provider"]} | {r["index_code"]} | {r["index_name"]} | [原文]({r["source"]}) |' for r in round_records]
    lines += ['', '## 目录采集／目标报告待补项','']
    lines += [f'- {r}' for r in plan.get('errors',[])]
    verify=ROOT/'historical-report-industry-verification.json'
    if verify.exists():
        v=read(verify)
        lines+=['','## 独立复核','',f'原始SQLite份额与同日净值独立复算{v["fund_windows_raw_db_checked"]}个基金窗口，全部行业拆分最大金额差{v["max_sector_cash_error_cny"]}元，问题{v["issues"]}项。测试同时核对跨页金额小数提取、经济日与披露日分离、仅保留真实报告期点及前十大未归一化。','']
    lines += ['', '## 剩余工作与文件','',
        '连续每日历史仍需：可追溯的每日／历史期指数权重或更完整ETF实际持仓、明确经济日期与发布时间、全年跟踪关系有效区间。当前报告期点是补证进展，不降低这些要求，也不等于全市场覆盖。',
        '[剩余映射逐只原因](REMAINING_MAPPING_AUDIT.md)；[一年逐日权重就绪审核](DAILY_INDUSTRY_READINESS.md)。',
        '[新增历史权重归档](ARCHIVED_WEIGHT_COVERAGE.md)；[一年历史披露持仓参考估算](DISCLOSED_INDUSTRY_HISTORY.md)；[历史报告期敞口CSV](industry-historical-report-periods.csv)；`backend/historical-report-industry.json`保存逐只ETF、逐只股票、行业生效日及文件哈希；`backend/historical-holdings/report-plan.json`保存全部采集计划与错误；原PDF／TXT仍在`backend/announcement-evidence/documents/`。','']
    (reports/'HISTORICAL_WEIGHT_PROGRESS.md').write_text('\n'.join(lines),encoding='utf8')
    print({'pending_mappings':ledger['status_counts'].get('pending',0),'historic_period_points':len(history['snapshots']),'accepted_reports':len(history['holdings_records'])})

if __name__=='__main__':main()
