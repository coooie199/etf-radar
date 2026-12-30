"""Recheck the seven uncovered dominant sectors down to dated stock evidence."""
import csv,hashlib,json
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from build_sw_exposure import stock_name
ROOT=Path(__file__).resolve().parent

def main():
    read=lambda name:json.loads((ROOT/name).read_text(encoding='utf8'))
    exposure=read('sw-industry-exposure.json');stocks=read('industry-exposure/stock-sw31.json')['stocks']
    sectors=sorted({r['sector'] for r in stocks.values()})
    covered={r['dominant_sector'] for r in exposure['records'] if r['dominant_sector']}
    missing=[s for s in sectors if s not in covered]
    pit=defaultdict(list)
    for r in read('sw-industry-pit-intervals.json')['records']:pit[r['stock_code']].append(r)
    ledger=read('etf-index-sector-ledger.json')['records'];records=[];details=[]
    for sector in missing:
        candidates=sorted(exposure['records'],key=lambda r:r['sector_weights_pct'].get(sector,0),reverse=True)[:5]
        best=candidates[0];relative=f'industry-exposure/{best["provider"].lower()}-{best["index_code"]}.json'
        source=read(relative);contributions=[];amount=Decimal(0)
        for row in source['rows']:
            code=str(row['成分券代码']).split('.')[0].zfill(6);name=row.get('成分券名称') or row.get('样本简称')
            day=str(row['日期'])[:10]
            if code not in stocks or stock_name(name)!=stock_name(stocks[code]['stock_name']):continue
            assignment=[r for r in pit[code] if r['in_date']<=day and (r['out_date'] is None or day<r['out_date'])]
            if len(assignment)!=1 or assignment[0]['sector']!=sector:continue
            weight=Decimal(str(row['权重']));amount+=weight
            evidence={'sector':sector,'index_provider':best['provider'],'index_code':best['index_code'],
                'stock_code':code,'stock_name':name,'weight_date':day,'weight_pct':str(weight),
                'industry_in_date':assignment[0]['in_date'],'industry_out_date':assignment[0]['out_date'],
                'weight_source':source['source'],'industry_source':'https://www.swsresearch.com/swindex/pdf/SwClass2021/StockClassifyUse_stock.xls'}
            contributions.append(evidence);details.append(evidence)
        error=abs(amount-Decimal(str(best['sector_weights_pct'].get(sector,0))))
        if error>Decimal('.00000001'):raise ValueError(f'{sector} independent recheck mismatch: {error}')
        etfs=[r['etf_code'] for r in ledger if r['index_code']==best['index_code'] and r.get('index_identity',{}).get('provider')==best['provider'] and r['relation_type']!='enhanced_benchmark']
        records.append({'sector':sector,'reason':'no_eligible_single_sector_index_in_current_covered_weights',
            'best_index':best['index_code'],'best_provider':best['provider'],'best_index_name':best['index_name'],
            'best_sector_weight_pct':str(amount),'dominant_sector':best['dominant_sector'],
            'unknown_weight_pct':best['unknown_weight_pct'],'mapped_etf_codes':etfs,'constituents_in_sector':contributions,
            'weight_source':source['source'],'weight_source_file':relative,
            'weight_source_sha256':hashlib.sha256((ROOT/relative).read_bytes()).hexdigest(),
            'independent_weight_error_pct':str(error),
            'top5_candidates':[{'provider':r['provider'],'index_code':r['index_code'],'index_name':r['index_name'],
                                'sector_weight_pct':r['sector_weights_pct'].get(sector,0),'unknown_weight_pct':r['unknown_weight_pct']} for r in candidates]})
    output={'records':records,'legacy_dominant_sector_label_count':len(covered),'selection_basis':'legacy_tag_examples_not_current_industry_data_gaps','weight_files_available':len(exposure['records']),
            'weight_collection_errors':exposure['errors'],
            'note':'Audit applies to successfully collected weights only, not a claim that no ETF exists anywhere. Missing-sector status is not suspension or zero fund flow.'}
    (ROOT/'industry-seven-evidence.json').write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf8')
    report=ROOT.parent/'reports'
    with (report/'industry-seven-constituents.csv').open('w',encoding='utf-8-sig',newline='') as f:
        fields=list(details[0]) if details else ['sector'];writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader();writer.writerows(details)
    lines=['# 原7个行业的部分敞口证据（不再按单归属门槛排除）','',
        f'前版标签样本取得{len(exposure["records"])}个指数权重文件，{len(covered)}/31个行业达到单归属条件。对被旧标签规则排除的{len(missing)}个行业，分别选取已采权重中该行业占比最高的指数，再逐只股票独立复算。',
        '复核使用权重经济日期对应的申万生效区间，代码与股票名称共同匹配；没有用当前持仓倒填历史。结果仅证明该批已采权重的覆盖情况。',
        '', '| 行业 | 最大已采权重 | 指数 | 对应ETF | 判定 |','|---|---:|---|---|---|']
    for row in records:
        lines.append(f'| {row["sector"]} | {row["best_sector_weight_pct"]}% | {row["best_index"]} {row["best_index_name"]} | {"、".join(row["mapped_etf_codes"]) or "未有已核实被动ETF关系"} | 按实际权重参与当前主展示 |')
    lines+=['', '逐股票权重、生效区间和来源链接见 [industry-seven-constituents.csv](industry-seven-constituents.csv)。完整前五候选、原始文件哈希、未知权重及逐项复算误差保存于 `backend/industry-seven-evidence.json`。',
        '', '## 处理结论','',
        '- 七个行业不能仅凭主题名称硬映射；仍可按真实权重展示部分行业敞口，不能按100%计入，也不能把未覆盖视作零资金。',
        '- 已查环境治理399806的官方产品为501030、164908，均为LOF；水环境治理930854官方产品表为空。未将它们混入ETF池。这只覆盖已查询候选，不推断市场永久不存在相应ETF。',
        '- 尚有官方权重采集错误，不能把“当前已采集权重中无符合项”写成“全市场无此类ETF”；错误记录在证据JSON中逐条保留。',
        '- 当前主展示取消60%／90%门槛；此前24/31仅是旧标签结果。以上7个行业均可按实际权重贡献敞口；当前完整金额见WEIGHTED_INDUSTRY_METHOD.md。没有将当前权重或新关系倒填历史。',
        '', '## 来源','', '[申万官方历史行业文件](https://www.swsresearch.com/swindex/pdf/SwClass2021/StockClassifyUse_stock.xls)；逐指数官方权重来源见CSV；[中证环境治理官方产品表](https://www.csindex.com.cn/csindex-home/index-list/queryByIndexCode/399806)。','']
    (report/'INDUSTRY_SEVEN_MAPPING_AUDIT.md').write_text('\n'.join(lines),encoding='utf8')
    print(json.dumps({'sectors_rechecked':len(records),'constituent_evidence_rows':len(details),'max_weight_error_pct':str(max(Decimal(r['independent_weight_error_pct']) for r in records))}))

if __name__=='__main__':main()
