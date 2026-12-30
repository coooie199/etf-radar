"""Exact-date coverage of downloaded archive weights, with no historical fills."""
import csv,json
from collections import Counter,defaultdict
from decimal import Decimal as D
from pathlib import Path
from build_sw_exposure import stock_name
ROOT=Path(__file__).resolve().parent
def main():
    read=lambda n:json.loads((ROOT/n).read_text(encoding='utf8'))
    archive=read('archived-index-weights.json');radar=read('rolling-radar-5d.json')['snapshots'];required=sorted({d for s in radar for d in s['dates']})
    pit=defaultdict(list)
    for r in read('sw-industry-pit-intervals.json')['records']:pit[r['stock_code']].append(r)
    names=read('industry-exposure/stock-sw31.json')['stocks'];group=defaultdict(list);detail=[]
    for r in archive['records']:
        weights=defaultdict(lambda:D(0));unknown=D(0)
        for c in r['components']:
            code=c['component_code'];rows=[s for s in pit[code] if s['sector'] and s['in_date']<=r['economic_date'] and (not s['out_date'] or r['economic_date']<s['out_date'])]
            identity_ok=code in names and stock_name(c['component_name'])==stock_name(names[code]['stock_name'])
            if len(rows)==1 and identity_ok:weights[rows[0]['sector']]+=D(c['weight'])
            else:unknown+=D(c['weight'])
        item={k:v for k,v in r.items() if k!='components'}
        item.update(sector_weights_pct={s:str(v) for s,v in weights.items()},unknown_sector_weight_pct=str(unknown))
        detail.append(item);group[(r['provider'],r['index_code'])].append(item)
    rows=[];missing=[]
    for (provider,code),records in sorted(group.items()):
        dates=sorted({r['economic_date'] for r in records})
        rows.append({'provider':provider,'index_code':code,'snapshot_count':len(records),'first_date':dates[0],'last_date':dates[-1],
                     'exact_required_dates_available':len(set(dates)&set(required)),
                     'five_day_windows_with_all_weight_dates':sum(set(s['dates'][1:]).issubset(dates) for s in radar),
                     'strict_pit_verified':False})
        missing.extend({'provider':provider,'index_code':code,'missing_weight_date':d,'reason':'no_exact_date_in_downloaded_archive'} for d in required if d not in dates)
    candidate_identities={(r['provider'],r['index_code']) for r in read('sw-industry-exposure.json')['records']}
    candidate_identities.update({('CSI','000300'),('CSI','000992'),('CNI','399006')})
    code_counts=Counter(code for _,code in candidate_identities)
    requested={identity for identity in candidate_identities if code_counts[identity[1]]==1}
    uncovered=sorted(requested-set(group))
    if len(requested)!=archive['requested_indices']:raise ValueError('Archived request universe changed; refresh source archive first')
    summary={'index_count':len(rows),'snapshot_count':len(detail),'requested_index_count':archive['requested_indices'],
             'source_errors':len(archive['errors']),'retry_not_before_utc':archive.get('retry_not_before_utc'),'first_date':min(r['economic_date'] for r in detail),
             'last_date':max(r['economic_date'] for r in detail),'required_date_count':len(required),'records':rows,
             'no_qualifying_window_snapshot':[{'provider':p,'index_code':c} for p,c in uncovered],
             'strict_pit_verified':False,'no_current_weight_backfill':True,'source_kind':'third_party_archive; original publication visibility unverified'}
    (ROOT/'archive-weight-coverage.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8')
    (ROOT/'archived-industry-weight-snapshots.json').write_text(json.dumps(detail,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    (ROOT.parent/'data/generated/archive-weight-coverage.js').write_text('window.ARCHIVE_WEIGHT_COVERAGE='+json.dumps(summary,ensure_ascii=False,separators=(',',':'))+';',encoding='utf8')
    reports=ROOT.parent/'reports'
    for filename,data in [('industry-archive-index-coverage.csv',rows),('industry-archive-missing-dates.csv',missing)]:
        with (reports/filename).open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
    lines=['# 历史指数权重归档：实际取得与缺口','',
      f'本轮公开归档请求{archive["requested_indices"]}个指数，实际取得{len(rows)}个指数、{len(detail)}个经济日期快照；{archive["requested_indices"]-len(rows)}个请求未返回合格窗口内快照，接口错误{len(archive["errors"])}项。不是全年逐日完整覆盖。',
      f'取得文件经济日期范围：{summary["first_date"]}至{summary["last_date"]}；需求覆盖{required[0]}至{required[-1]}的{len(required)}个数据日期。日期缺口逐指数列出，不以月末／当前文件代替。',
      ('本轮剩余接口错误涉及限流，Retry-After时间（UTC）为'+str(archive.get('retry_not_before_utc'))+'。遵守服务端限流，不轮换身份绕过限流。' if archive['errors'] else '本轮请求未留下接口错误；未覆盖的指数可能没有窗口内快照，需按原始响应逐项判断。先前限流时间仅是历史记录。'),
      '', '## 来源与验证','',
      '[FTShare开源接口说明](https://github.com/FTShare-Lab/FTShare-skill/blob/main/ftshare-market-data/sub-skills/index-weight-summary/SKILL.md)与[开源客户端](https://github.com/xianyu22/FTdata/blob/main/scripts/index/get_index_weight.py)提供访问线索。旧data路由返回明确迁移提示，跟随公开gateway接口取得数据；没有注册、使用Token、购买或绕过登录。',
      '权重字段按百分比读取，逐快照检查证券代码唯一、非负、合计接近100%（偏离不超过0.5个百分点是项目数据质检容差，不是行业归属门槛）；权重尾差单列不归一化。股票以代码及名称确认身份，再按经济日联查申万历史有效区间，未知部分保留。',
      '公开归档不是原指数公司完整每日授权数据；归档字段无原始发布时间。源上游、历史修订及币种版本仍需复核，不直接计入严格PIT就绪数。原始JSON、Excel和下载哈希保留在backend/historical-weights/ftshare/。',
      '', '## 原始Excel抽查','', '| 指数 | 经济日期 | 核对 |','|---|---|---|']
    for sample in archive['sample_original_files']:
        lines.append(f'| {sample["index_code"]} | {sample["economic_date"]} | '+(sample.get('error') or f'{sample["rows"]}行；SHA256 {sample["sha256"]}')+' |')
    lines+=['','## 逐指数覆盖','', '| 提供方 | 指数 | 快照数 | 最早日 | 最晚日 | 需求日期精确命中 | 五日权重全齐窗口 |','|---|---|---:|---|---|---:|---:|']
    lines += [f'| {r["provider"]} | {r["index_code"]} | {r["snapshot_count"]} | {r["first_date"]} | {r["last_date"]} | {r["exact_required_dates_available"]}/{len(required)} | {r["five_day_windows_with_all_weight_dates"]} |' for r in rows]
    lines+=['','## 请求成功但窗口内无合格快照','',
            f'以下{len(uncovered)}个代码的缓存响应为成功状态，但`index_weights`为空；不在覆盖表中。不能把此接口的空结果误写成指数不存在。',
            '、'.join(f'{p}:{c}' for p,c in uncovered) if uncovered else '无。']
    lines+=['','[覆盖CSV](industry-archive-index-coverage.csv)；[精确缺失日期CSV](industry-archive-missing-dates.csv)。未成功请求项详见backend/archived-index-weights.json，不把限流误写为指数无历史。','']
    (reports/'ARCHIVED_WEIGHT_COVERAGE.md').write_text('\n'.join(lines),encoding='utf8')
    print({k:v for k,v in summary.items() if k!='records'})
if __name__=='__main__':main()
