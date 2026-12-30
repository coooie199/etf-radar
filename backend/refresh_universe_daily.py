"""Update the ETF code roster from the two exchanges' exact-date share lists."""
import argparse
import json
from pathlib import Path

import pandas as pd

from build_universe import ROOT

def main():
    p=argparse.ArgumentParser();p.add_argument('--date',required=True);args=p.parse_args()
    day=args.date
    path=ROOT/'universe.json'
    old=json.loads(path.read_text(encoding='utf8'))
    by_code={r['code'].strip():{**r,'code':r['code'].strip()} for r in old['universe']}
    sse=json.loads((ROOT/'industry-raw'/f'sse-{day}.json').read_text(encoding='utf8'))['result']
    xlsx=ROOT/'industry-raw'/f'szse-{day}.xlsx'
    frame=pd.read_excel(xlsx,dtype=str)
    if len(frame.columns)<4:raise ValueError('SZSE daily share structure changed')
    active={r['SEC_CODE'] for r in sse}|set(frame['基金代码'].str.strip())
    if len(active)!=(len(sse)+len(frame)):raise ValueError('duplicate or cross-listed ETF code in official shares')
    added=[]
    for r in sse:
        code=r['SEC_CODE']
        if code not in by_code:
            by_code[code]={'code':code,'name':r['SEC_NAME'],'exchange':'SSE',
                           'exchange_type':r.get('ETF_TYPE') or '待核','mapping_status':'pending',
                           'first_seen_in_daily_shares':day}
            added.append(code)
    for row in frame.itertuples(index=False,name=None):
        code=str(row[1]).strip()
        if code not in by_code:
            by_code[code]={'code':code,'name':str(row[2]),'exchange':'SZSE',
                           'exchange_type':'待核','mapping_status':'pending',
                           'first_seen_in_daily_shares':day}
            added.append(code)
    inactive=[]
    for code,record in by_code.items():
        record['active_latest']=code in active
        if record['active_latest']:record['last_seen_in_daily_shares']=day
        else:inactive.append(code)
    previous_new={code for code,r in by_code.items() if r.get('first_seen_in_daily_shares')==day}
    old['as_of']=day
    old['universe']=list(by_code.values())
    old['latest_active_count']=len(active)
    old['new_codes_on_latest_day']=sorted(previous_new|set(added))
    old['inactive_codes_on_latest_day']=sorted(inactive)
    path.write_text(json.dumps(old,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({'date':day,'active_codes':len(active),'added':added,'inactive_count':len(inactive)},ensure_ascii=False))

if __name__=='__main__':main()
