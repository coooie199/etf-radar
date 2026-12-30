"""Merge exchange-listed ETFs independently of daily share availability."""
import json
from exchange_probe import read
from build_universe import ROOT

def main():
    path=ROOT/'universe.json';universe=json.loads(path.read_text(encoding='utf8'))
    known={r['code'].strip():r for r in universe['universe']}
    url='https://query.sse.com.cn/commonQuery.do?isPagination=true&pageHelp.pageSize=3000&pageHelp.pageNo=1&sqlId=COMMON_JJZWZ_JJLB_L'
    raw=read(url,'https://etf.sse.com.cn/')
    data=json.loads(raw)
    if not data.get('result'):raise ValueError('empty SSE listing')
    if len(data['result'])!=int(data['pageHelp']['total']):raise ValueError('SSE listing pagination incomplete')
    (ROOT/'roster-audit/sse-listed.json').write_text(raw,encoding='utf8')
    listed=[r for r in data['result'] if r['CATEGORY'].startswith('F1')]
    added=[]
    for row in listed:
        code=row['FUND_CODE']
        if code in known:
            known[code]['listed_official']=True
            known[code]['official_listing_date']=row['LISTING_DATE']
        if code not in known:
            known[code]={'code':code,'name':row['FUND_EXPANSION_ABBR'],
                         'exchange':'SSE','exchange_type':'货币ETF' if row['CATEGORY']=='F150' else '待核',
                         'listed':row['LISTING_DATE'],'mapping_status':'pending',
                         'active_latest':False,'listed_official':True,
                         'source':'https://query.sse.com.cn/commonQuery.do?sqlId=COMMON_JJZWZ_JJLB_L'}
            added.append(code)
    universe['universe']=list(known.values())
    universe['official_sse_listed_etfs']=len(listed)
    path.write_text(json.dumps(universe,ensure_ascii=False,indent=2),encoding='utf8')
    report={'sse_listed_etfs':len(listed),'added_codes':added,'cumulative_project_codes':len(known),
            'note':'Official listing is independent of shares availability. Added money ETFs have no verified daily shares/NAV history in this project and remain separate from stock flows.'}
    (ROOT/'official-roster-merge.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(report,ensure_ascii=True))

if __name__=='__main__':main()
