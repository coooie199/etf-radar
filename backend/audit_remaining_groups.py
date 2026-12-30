"""Describe exact missing endpoints and ETF rows for every unplotted group."""
import json,sqlite3
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def main():
    read=lambda name:json.loads((ROOT/name).read_text(encoding='utf8'))
    radar=read('rolling-radar-5d.json')['snapshots'][-1]
    db=sqlite3.connect(ROOT/'history.sqlite')
    lifecycle={r['code']:r for r in read('fund-lifecycle-events.json')['records']}
    rows=[]
    for group in radar['groups']:
        if group['complete']:continue
        endpoints=[]
        if group['index_provider']=='CSI':
            for day in (radar['baseline_date'],radar['as_of']):
                if not db.execute('SELECT 1 FROM idx WHERE code=? AND date=?',(group['index_code'],day)).fetchone():endpoints.append(day)
        details=[]
        for detail in group['missing_details']:
            code=detail['etf_code'];last=db.execute('SELECT max(date) FROM nav WHERE code=?',(code,)).fetchone()[0]
            details.append({**detail,'last_available_nav':last,'lifecycle':lifecycle.get(code)})
        rows.append({'index_code':group['index_code'],'index_name':group['index_name'],
                     'reasons':group['missing_reasons'],'missing_index_endpoints':endpoints,'etf_gaps':details})
    db.close()
    (ROOT/'remaining-group-audit.json').write_text(json.dumps({'as_of':radar['as_of'],'records':rows},ensure_ascii=False,indent=2),encoding='utf8')
    lines=['# 剩余不可绘制指数组逐组审核','',f'截至{radar["as_of"]}，完整{radar["complete_groups"]}/{len(radar["groups"])}组，剩余{len(rows)}组。原因可重叠。','',
           '| 指数代码 | 指数名称 | 缺指数日期 | ETF缺口及原因 |','|---|---|---|---|']
    for row in rows:
        text=[]
        for d in row['etf_gaps']:
            text.append(d['etf_code']+'：缺份额 '+','.join(d['share_dates'])+'；缺净值 '+','.join(d['nav_dates'])+'；最近NAV '+str(d['last_available_nav'])+('；有终止上市/清算事件报告，保持缺失' if d['lifecycle'] else ''))
        lines.append(f'| {row["index_code"]} | {row["index_name"]} | {", ".join(row["missing_index_endpoints"]) or "—"} | {"；".join(text) or "—"} |')
    lines+=['','159895事件依据：[证券公司终止上市提示](https://www.dtsbc.com.cn/main/a/20261217/33951.html)。缺失保持空值，未以清算或缺失代替申赎。','']
    (ROOT.parent/'reports'/'REMAINING_GROUP_AUDIT.md').write_text('\n'.join(lines),encoding='utf8')
    print(json.dumps({'complete':radar['complete_groups'],'remaining':len(rows)}))
if __name__=='__main__':main()
