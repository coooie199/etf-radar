"""Per-listed-ETF history availability, without confusing roster with data coverage."""
import json,sqlite3
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parent
def main():
    read=lambda name:json.loads((ROOT/name).read_text(encoding='utf8'))
    listed={r['FUND_CODE']:{'code':r['FUND_CODE'],'name':r['FUND_EXPANSION_ABBR'],'exchange':'SSE','listed':r['LISTING_DATE'],'category':r['CATEGORY']}
            for r in read('roster-audit/sse-listed.json')['result'] if r['CATEGORY'].startswith('F1')}
    listed.update({r['code']:r for r in read('etf-roster-audit.json')['records']})
    db=sqlite3.connect(ROOT/'history.sqlite');latest=db.execute('select max(date) from shares').fetchone()[0]
    records=[]
    for code,m in sorted(listed.items()):
        s=db.execute('select count(*),min(date),max(date) from shares where code=?',(code,)).fetchone()
        n=db.execute('select count(*),min(date),max(date) from nav where code=?',(code,)).fetchone()
        matched=db.execute('select count(*) from shares s join nav n on n.code=s.code and n.date=s.date where s.code=?',(code,)).fetchone()[0]
        profile=ROOT/'profiles'/f'{code}.json'
        p=json.loads(profile.read_text(encoding='utf8')) if profile.exists() else {}
        records.append({**m,'share_rows':s[0],'first_share':s[1],'last_share':s[2],
                        'nav_rows':n[0],'first_nav':n[1],'last_nav':n[2],'matched_rows':matched,
                        'missing_nav_on_share_dates':s[0]-matched,'fund_type':p.get('fund_type'),
                        'tracking_underlying':p.get('tracking_name'),
                        'status':'no_official_share_history' if not s[0] else 'nav_gaps' if matched<s[0] else 'share_dates_matched',
                        'note':'Money-fund income per 10000 units is not unit NAV; no substitution permitted.' if m.get('category')=='F150' else None})
    db.close()
    status=Counter(r['status'] for r in records)
    out={'as_of':latest,'listed_count':len(records),'status_counts':dict(status),'records':records,
         'note':'Coverage is measured only against observed share dates. Matching every observed date does not establish full expected trading-date history or verified historical mappings.'}
    (ROOT/'full-etf-history-audit.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    lines=['# 全部上市 ETF 历史覆盖审计','',f'当前两所正式上市清单 **{len(records)}** 只；数据截止 **{latest}**。逐只证据见 `full-etf-history-audit.json`。','',
           '| 状态 | ETF 数 |','|---|---:|']+[f'| {k} | {v} |' for k,v in status.items()]
    lines+=['','已观测份额日期匹配完整不等于一年交易日全覆盖。无份额历史的基金保持缺失；货币基金万份收益与单位净值分开，不能替代。','',
            '## 尚无官方份额历史的上市基金','','| ETF | 名称 | 上市日期 | 类别 |','|---|---|---|---|']
    lines += [f'| {r["code"]} | {r["name"]} | {r.get("listed")} | {r.get("category",r.get("exchange"))} |' for r in records if not r['share_rows']]
    (ROOT.parent/'reports'/'FULL_ETF_HISTORY_AUDIT.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
    sse=sum(r['exchange']=='SSE' for r in records);szse=sum(r['exchange']=='SZSE' for r in records)
    roster_lines=['# 上市ETF清单与数据池差额','',
        f'当前官方上市名单：上交所{sse}只、深交所{szse}只，合计{len(records)}只。数据观察日{latest}。',
        f'其中{status["no_official_share_history"]}只在本项目没有官方历史份额，主要为上交所货币ETF，已保留在全量清单中；未混入股票行业计算。',
        '新浪原文称截至12月5日上市1746只。该历史时点与当前上市名单不同，尚须按上市、退市事件逐只对齐，不能把总数相减当作已核实漏采代码。',
        '逐只名单、历史行数和缺失状态见 full-etf-history-audit.json。']
    (ROOT.parent/'reports'/'ETF_ROSTER_RECONCILIATION.md').write_text('\n\n'.join(roster_lines)+'\n',encoding='utf8')
    print(json.dumps({'listed':len(records),'status':dict(status)},ensure_ascii=False))
if __name__=='__main__':main()
