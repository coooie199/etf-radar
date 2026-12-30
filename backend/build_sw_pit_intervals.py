"""Reconstruct effective industry intervals from official historical assignment rows."""
import json,hashlib
from collections import defaultdict,Counter
from pathlib import Path
from datetime import datetime,timezone
import pandas as pd
ROOT=Path(__file__).resolve().parent
SEED=ROOT/'industry-exposure/pit-seed'
def main():
    stock_path=SEED/'official-StockClassifyUse_stock.xls';class_path=SEED/'official-SwClassCode_2021.xls'
    taxonomy=pd.read_excel(class_path);history=pd.read_excel(stock_path)
    if len(history)<5000 or len(taxonomy)<400:raise ValueError('Historical seed appears incomplete or a test fixture')
    labels={str(int(r['行业代码'])).zfill(6):str(r['一级行业名称']) for _,r in taxonomy.iterrows() if pd.notna(r['一级行业名称'])}
    if len(set(labels.values()))!=31:raise ValueError('Expected SW2021 taxonomy of 31 sectors')
    rows=defaultdict(dict);conflicts=[]
    for _,r in history.iterrows():
        code=str(int(r['股票代码'])).zfill(6);day=pd.Timestamp(r['计入日期']).date().isoformat();industry=str(int(r['行业代码'])).zfill(6)
        if day in rows[code] and rows[code][day]['industry_code']!=industry:
            conflicts.append({'code':code,'date':day});continue
        rows[code][day]={'stock_code':code,'industry_code':industry,'in_date':day,
                         'source_updated_at':str(r['更新日期']),'sector':labels.get(industry)}
    if conflicts:raise ValueError('Conflicting assignments on the same effective date: '+str(conflicts[:5]))
    intervals=[]
    for code,by_date in rows.items():
        ordered=sorted(by_date.values(),key=lambda r:r['in_date'])
        for n,row in enumerate(ordered):
            intervals.append({**row,'out_date':ordered[n+1]['in_date'] if n+1<len(ordered) else None,
                              'out_date_basis':'next_recorded_assignment_exclusive' if n+1<len(ordered) else 'open_latest_record',
                              'taxonomy':'SW2021' if row['sector'] else 'unresolved_legacy_code'})
    radar=json.loads((ROOT/'rolling-radar-5d.json').read_text(encoding='utf8'))
    daily=[]
    for snap in radar['snapshots']:
        day=snap['as_of'];counts=Counter(r['sector'] for r in intervals if r['sector'] and r['in_date']<=day and (r['out_date'] is None or day<r['out_date']))
        daily.append({'date':day,'recorded_sector_stock_count':sum(counts.values()),'sector_stock_counts':dict(counts)})
    sources=[{'file':str(p.relative_to(ROOT)),'url':'https://www.swsresearch.com/swindex/pdf/SwClass2021/'+p.name.removeprefix('official-'),
              'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in [stock_path,class_path]]
    result={'observed_at':datetime.now(timezone.utc).isoformat(),'source_rows':len(history),'stock_codes':len(rows),
            'sector_count':31,'records':intervals,'daily_coverage':daily,'sources':sources,
            'semantics':'effective-date reconstruction using recorded transitions; not proof of original publication availability',
            'limitation':'Next entry date supplies the exclusive end of the previous assignment. Open latest records do not assert active listing. Historical index weights and ETF mapping validity remain separate gates.'}
    (ROOT/'sw-industry-pit-intervals.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    lines=['# 申万历史行业有效区间审核','',f'已从申万官方完整文件导入{len(history)}条记录、{len(rows)}个股票代码，分类字典验证31个一级行业。重建{len(intervals)}条有效区间，覆盖项目{len(daily)}个观察日。',
           '', '计入日包含、下一条计入日作为上一归属的排除日；末条为开放记录。不同于“当前成员向历史倒填”，这里逐只采用官方历史变更记录。代码同日冲突会停止构建，不静默覆盖。',
           '', '这是经济有效日期的历史重建；原始发布时间与历次修订可见性尚未证实，不能称为完整可交易时点数据。股票上市状态、ETF跟踪指数变更和指数历史权重仍需各自校验。',
           '', '官方文件经补全中间证书链下载，保留TLS验证；下载哈希及URL保存于 `sw-industry-pit-intervals.json`。开源项目中的11行测试夹具未用于生产。',
           '', f'首日有已记录行业归属的股票{daily[0]["recorded_sector_stock_count"]}个，末日{daily[-1]["recorded_sector_stock_count"]}个；这些数量包含历史代码，不等于当日在市股票数量。','']
    (ROOT.parent/'reports'/'SW_PIT_INTERVAL_AUDIT.md').write_text('\n'.join(lines),encoding='utf8')
    print({'source_rows':len(history),'stocks':len(rows),'intervals':len(intervals),'observation_days':len(daily)})
if __name__=='__main__':main()
