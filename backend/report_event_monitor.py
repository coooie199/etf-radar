"""Operational disclosure/dated-event audit and a small browser payload."""
import csv,json
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from fund_status import lifecycle
ROOT=Path(__file__).resolve().parent
def main():
    read=lambda n:json.loads((ROOT/n).read_text(encoding='utf8'))
    delta=read('announcement-delta.json');registry=read('critical-event-registry.json');events=registry['events']
    day=read('rolling-radar-5d.json')['snapshots'][-1]['as_of'];roster={r['code']:r for r in read('universe.json')['universe']}
    rows=[]
    for event in events:
        rows.append({'etf_code':event['etf_code'],'etf_name':roster.get(event['etf_code'],{}).get('name',''),
            'kind':event['kind'],'verification':event['status'],'effective_date':event.get('effective_date') or '',
            'publication_date':event.get('published_date') or '', 'effective_on_observation':bool(event.get('effective_date') and event['effective_date']<=day),
            'lifecycle_on_observation':lifecycle(event['etf_code'],day),'title':event['title'],
            'reason':event.get('review_reason',''),'source':event['source']})
    path=ROOT.parent/'reports/announcement-event-ledger.csv'
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]) if rows else ['etf_code']);writer.writeheader();writer.writerows(rows)
    confirmed=[e for e in events if e['status']=='confirmed'];pending=[e for e in events if e['status']!='confirmed']
    publisher_path=ROOT/'index-announcement-watch.json'
    publishers=read(publisher_path.name) if publisher_path.exists() else {'records':[],'errors':[{'error':'独立指数公告目录尚未检查'}]}
    payload={'checked_at_utc':registry['checked_at_utc'],'as_of':day,'scan_start':delta['start'],'scan_end':delta['end'],
        'requested_codes':delta['requested_codes'],'checked_codes':delta['checked_codes'],'feed_errors':len(delta['errors']),
        'confirmed_records':len(confirmed),'pending_records':len(pending),'events':rows,
        'publisher_notice_count':len(publishers['records']),'publisher_errors':publishers['errors'],
        'split_policy':'only source-confirmed ratio on its effective date','holdings_policy':'never carry pre-transformation holdings across a confirmed tracking change',
        'no_current_weight_backfill':True}
    (ROOT/'event-monitor.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf8')
    (ROOT.parent/'data/generated/event-monitor.js').write_text('window.EVENT_MONITOR='+json.dumps(payload,ensure_ascii=False,separators=(',',':'))+';',encoding='utf8')
    lines=['# 每日增量更新与关键公告审核','',f'审核生成：{datetime.now(timezone.utc).isoformat()}；计算观察日：{day}。','',
        f'本轮扫描{delta["start"]}至{delta["end"]}的公告，覆盖{delta["checked_codes"]}/{delta["requested_codes"]}个ETF代码，接口失败{len(delta["errors"])}项；新到／变更目录记录{delta["new_or_changed_records"]}条。',
        f'关键候选按ETF和公告计{len(events)}条，已确认{len(confirmed)}条，待核{len(pending)}条。同一公告可涉及多个ETF；多份公告可证实同一经济事件，执行时按基金、事件及日期去重，不能将记录数当作基金数。','',
        '## 每日流程','',
        '1. 以独立交易日历选上一交易日，回看若干交易日补份额、同日NAV与指数行情；官方NAV优先，东方财富补同日缺口，不替换成价格或昨日净值。',
        '2. 公告默认重叠回看14个日历日，原始分页、URL和哈希归档；成功代码推进检查状态，失败不冒充无公告。近期目录合并旧历史目录，供下一步采集新报告，避免缓存永久不更新。',
        '3. 标题只筛候选，下载原文核实ETF身份、生效日期及事件字段。日期缺失、多基金不明、只写风险提示、缺指数代码或折算方向的均待核，不直接改数；NAV异常基金另检查其历史公告目录。',
        '4. 经核实的拆分只在生效日调整份额差分；跟踪指数切换保留前后命名空间及有效期，跨切换窗口阻断指数可比收益。缺切换后持仓时，行业穿透留缺，不继续用旧持仓跨转型。',
        '5. 退市从生效日起退出活跃池；清算报告如明确最后运作日，则该日仍可参与历史计算，从下一自然日起退出正常运作统计。暂停／恢复申赎公告只作状态提示，不自动制造零申赎。',
        '6. 重算、对账、更新网页及Markdown报告；不将手动运行视为连续十交易日07:30验收。未配置或未验证系统定时任务，不声称无人值守已上线。','',
        '## 本轮可执行事件','', '| ETF | 事件 | 生效／最后运作日 | 当前状态 | 证据 |','|---|---|---|---|---|']
    seen=set()
    for e in confirmed:
        if e['kind']=='subscription_status':continue
        key=(e['etf_code'],e['kind'],e['effective_date'])
        if key in seen:continue
        seen.add(key);lines.append(f'| {e["etf_code"]} | {e["kind"]} | {e["effective_date"]} | {lifecycle(e["etf_code"],day)} | [原公告]({e["source"]}) |')
    lines+=['','已核实申赎状态公告'+str(sum(e['kind']=='subscription_status' for e in confirmed))+'条，仅用于提示业务安排；多ETF总公告、日期或身份不明确的仍需核实。',
        '历史已验证折算与指数方法变更仍保留在原证据文件；增量登记不覆盖旧记录。未来生效事件只提示，不提前修改当前成员。',
        '', '## 指数公司独立公告目录','',
        f'本轮额外检查中证官方公告搜索和国证官方公告目录，取得{len(publishers["records"])}条近期公告；请求问题{len(publishers["errors"])}项。公开目录扫描并不证明所有提供方、语种及历史分页完整。',
        '中证入口参考[Microsoft Qlib开源采集器](https://github.com/microsoft/qlib/blob/main/scripts/data_collector/cn_index/collector.py)，实际请求中证官方接口并保存本次响应；国证保存官方公开目录、PDF及提取文本。记录在backend/index-announcement-watch.json和announcement-evidence/index-publishers/。',
        '公告中的六位数字也可能是股票代码；必须同时匹配提供方、指数身份及正文上下文，不能把成份股代码当指数代码。当前目录线索进入复核，不自动覆盖基金标的或持仓权重。',
        '普通样本调入调出不等于ETF更换跟踪指数，不能机械重置指数收益或整体改归行业；持仓权重仍需有对应经济日期的真实来源。新指数发布也不意味着现有ETF自动转跟该指数。',
        '', '| 提供方 | 日期 | 公告 | 当前处理 |','|---|---|---|---|',
        *[f'| {r["provider"]} | {r.get("published_date") or "待核"} | [{r["title"]}]({r["source"]}) | 目录线索保留，核实影响范围后再改数 |' for r in publishers['records']],
        '## 重算边界','',
        '历史结果按经济生效日修订，保留公告发布时间与抓取证据；不代表历史当时已经知道该信息。行业曲线仍是资金日之前已披露持仓的滞后代理，严格PIT与原始修订可见性尚未完备。',
        '普通指数调样没有获得完整新权重时，不凭公告名称编造权重；变更前后代码未核实的也不自动猜。增量检查成功不表示所有候选都已核实。',
        '[逐公告台账](announcement-event-ledger.csv) · [行业及数据缺口](INDUSTRY_EXPANSION_AUDIT.md)','']
    schedule_path=ROOT/'scheduled-task-status.json'
    if schedule_path.exists():
        schedule=read(schedule_path.name)
        lines+=['## 调度状态','',
            '本机计划任务已撤销，当前不在用户电脑上持续后台运行。每日入口backend/daily_incremental_update.py已完成实际采集与重算验证，后续供云端调度调用；本轮未上传GitHub或启用云端定时任务。' if not schedule.get('registered') else '本机计划任务已登记，但注册不等于实际运行通过，仍需连续十交易日验收。',
            '本轮手动执行未达到连续十交易日07:30生产验收，不能将脚本已实现或任务曾注册写成已达标。','']
    (ROOT.parent/'reports/DAILY_INCREMENTAL_EVENT_AUDIT.md').write_text('\n'.join(lines),encoding='utf8')
    print({k:v for k,v in payload.items() if k!='events'})
if __name__=='__main__':main()
