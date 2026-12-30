"""Record the actual supplementation delta separately from market freshness."""
import csv,json
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def main():
    read=lambda n:json.loads((ROOT/n).read_text(encoding='utf8'))
    baseline=read('supplement-runs/2026-12-29/baseline.json')['published_before_this_run']
    archive=read('archived-index-weights.json');history=read('historical-report-industry.json');primary=read('disclosed-industry-history.json')
    prices=read('sw-industry-price-history.json');price_audit=read('sw-price-supplement-audit.json');plan=read('historical-holdings/report-plan.json')
    weight_coverage=read('archive-weight-coverage.json');uncovered=weight_coverage['no_qualifying_window_snapshot']
    usable=[s for s in primary['snapshots'] if s['included_etf_count']];last=usable[-1]
    scope={(r['provider'],r['index_code']):r['index_name'] for r in read('sw-industry-exposure.json')['records']}
    remaining=[{'provider':r['provider'],'index_code':r['index_code'],'index_name':scope.get((r['provider'],r['index_code']),'待核'),
                'reason':r['error'],'retry_not_before_utc':archive['retry_not_before_utc']} for r in archive['errors']]
    with (ROOT.parent/'reports/industry-weight-retry-remaining.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=['provider','index_code','index_name','reason','retry_not_before_utc']);writer.writeheader();writer.writerows(remaining)
    status={'processed_on':datetime.now(timezone.utc).astimezone().date().isoformat(),'market_observation_as_of':primary['snapshots'][-1]['as_of'],
       'latest_calculable_as_of':last['as_of'],'historical_etfs_before':baseline['last_usable_etfs'],'historical_etfs_after':last['included_etf_count'],
       'candidate_etfs':len(plan['target_codes']),'accepted_reports':len(history['holdings_records']),
       'weight_indices':archive['covered_indices'],'weight_snapshots':len(archive['records']),'remaining_weight_requests':len(remaining),
       'weight_indices_without_window_snapshot':len(uncovered),
       'sample_aum_coverage_pct':last['sample_baseline_aum_coverage_pct'],'identified_reference_aum_pct':last['identified_reference_baseline_aum_pct'],
       'industry_prices_added':len(price_audit['added_records']),'industry_prices_remaining':len(price_audit['remaining']),
       'no_current_weight_backfill':True,'remote_published':False}
    recovery_path=ROOT/'recent-history-update.json'
    if recovery_path.exists():
        recovery=read(recovery_path.name)
        status['recent_collection']={k:recovery.get(k) for k in ('start','end','result','finished_at_utc')}
    (ROOT/'supplement-status.json').write_text(json.dumps(status,ensure_ascii=False,indent=2),encoding='utf8')
    (ROOT.parent/'data/generated/supplement-status.js').write_text('window.SUPPLEMENT_STATUS='+json.dumps(status,ensure_ascii=False,separators=(',',':'))+';',encoding='utf8')
    foreign=[r for r in history['errors'] if r['error'].startswith('non_mainland_')];unresolved=len(history['errors'])-len(foreign)
    lines=['# 历史数据补采及部署准备：2026-12-29','',
      f'历史数据补采日期{status["processed_on"]}；市场观察数据仍截至{status["market_observation_as_of"]}，最近可算日{last["as_of"]}。补采不是最新行情自动更新，不修改行情日期。',
      '', '## 重点变化','', '| 项目 | 此前 | 当前 |','|---|---:|---:|',
      f'| 最近可算窗口ETF数 | {baseline["last_usable_etfs"]} | {last["included_etf_count"]} |',
      f'| 一年首窗ETF数 | {baseline["first_window_etfs"]} | {usable[0]["included_etf_count"]} |',
      f'| 有历史权重快照的指数 | {baseline["archived_indices"]} | {archive["covered_indices"]} |',
      f'| 历史权重快照 | {baseline["weight_snapshots"]} | {len(archive["records"])} |',
      f'| 权重请求接口错误 | 80 | {len(remaining)} |',
      '', '## ETF历史持仓','',
      f'候选范围扩大至{len(plan["target_codes"])}只ETF；计划{len(plan["records"])}份报告，接受{len(history["holdings_records"])}份、{len({r["etf_code"] for r in history["holdings_records"]})}只ETF、{sum(len(r["constituents"]) for r in history["holdings_records"])}条股票行。',
      f'最近可算日，样本基期规模覆盖参考池{float(last["sample_baseline_aum_coverage_pct"]):.2f}%，实际已穿透到行业的规模占参考池{float(last["identified_reference_baseline_aum_pct"]):.2f}%；不能把规模覆盖率当作行业识别完整率。',
      f'{len(foreign)}份报告只有港股代码持仓，不强归申万；{unresolved}份格式或质量尚未核定，保留隔离；{len(plan["errors"])}项采集目录／目标报告问题按原样留缺，不认定它们停牌或退市。本轮不继续逐个攻克这些边缘格式。',
      '选取资金日之前已披露的历史报告作代理，按股票历史行业有效区间穿透，未披露部分和不能识别的证券保留未知。未用当前持仓／权重倒填；报告之间冻结权重仍是代理估算，不是每日真实持仓或严格PIT。',
      '', '## 历史指数权重续采','',
      f'公开归档共请求{archive["requested_indices"]}个指数，取得目标区间快照的有{archive["covered_indices"]}个，接口错误{len(remaining)}项；另外{len(uncovered)}个请求没有合格窗口内快照，不能和限流混为一谈。相对本轮基线新增{archive["covered_indices"]-baseline["archived_indices"]}个有快照的指数。',
      f'相对本轮基线新增{len(archive["records"])-baseline["weight_snapshots"]}份真实经济日期快照。月末／调样日文件不延填到中间日期；原始发布时间缺失仍不计严格PIT。未覆盖指数及理由见[归档覆盖审核](ARCHIVED_WEIGHT_COVERAGE.md)，接口错误队列见[industry-weight-retry-remaining.csv](industry-weight-retry-remaining.csv)。',
      '', '## 行业行情补数','',
      f'申万官方历史行情缺项，改用官方指数分析日报按同一指数代码、同一经济日期补齐{len(price_audit["added_records"])}条。已有重叠记录先逐项核对，冲突不覆盖。原响应、哈希及来源保留于backend/industry-prices/daily-analysis/。',
      f'当前31行业共{sum(len(r["prices"]) for r in prices["records"])}条价格记录，仍缺{len(price_audit["remaining"])}条，集中于'+ '、'.join(sorted({r['date'] for r in price_audit['remaining']}))+'。两个官方接口均未给出该日记录，不能据此断定休市或停牌，不以相邻日期价格代替。资金计算不依赖这列行情。',
      '', '## 本地部署包','',
      'dist/仅包含网页、生成数据和公开审核报告，原SQLite、PDF及采集证据仍保留本地。大数据脚本按观察日分片，单文件预算20 MiB，以适配GitHub网页25 MiB上传限制；分片不等于压缩，首次加载总量仍较大。',
      '提供手动触发的Pages工作流模板及README，尚未创建仓库、上传或发布。Pages只托管静态文件，不会自动运行现有本机采集流程；未来云端日更仍需另行配置数据持久化及失败补数。',
      '[GitHub文件限制](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github)；[Pages限制](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits)；[官方工作流说明](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)。',
      '', '## 验证','']
    for name in ('disclosed-industry-verification.json','industry-drilldown-verification.json','archive-weight-verification.json','two-view-verification.json','static-package-verification.json'):
        if (ROOT/name).exists():lines.append('- '+name+'：`'+json.dumps(read(name),ensure_ascii=False)+'`')
    browser=ROOT.parent/'browser-check/interaction-verification.json'
    if browser.exists():
        result=json.loads(browser.read_text(encoding='utf8'))
        lines+=['','真实Chrome部署包验收：'+('全部交互检查通过' if all(result['checks'].values()) else '存在未通过检查')+'；本轮直接载入dist中的分片脚本，验证三视角、下钻金额守恒及悬停。尚未验证GitHub服务器或其他设备实际联网访问。','']
    lines+=['','[三视角与下钻口径](THREE_VIEW_NAVIGATION_AUDIT.md)；[逐ETF逐窗口纳入原因](industry-etf-window-coverage.csv)；[逐报告隔离原因](industry-report-exclusions.csv)。','']
    (ROOT.parent/'reports/SUPPLEMENT_PROGRESS_2026-12-29.md').write_text('\n'.join(lines),encoding='utf8');print(status)
if __name__=='__main__':main()
