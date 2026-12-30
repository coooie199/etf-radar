"""Re-query EM day-end NAV for code/date gaps, preserving source and conflicts."""
import hashlib
import json
import sqlite3
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

from build_universe import ROOT
from exchange_probe import read

OUT=ROOT/'supplements'/'nav-refresh'
OUT.mkdir(parents=True,exist_ok=True)


def main():
    db=sqlite3.connect(ROOT/'history.sqlite')
    gaps=defaultdict(set)
    for code,day in db.execute('SELECT s.code,s.date FROM shares s LEFT JOIN nav n ON s.code=n.code AND s.date=n.date WHERE n.code IS NULL'):
        gaps[code].add(day)
    db.close()
    added=[];conflicts=[];errors=[]
    for code in sorted(gaps):
        path=ROOT/'fund-history'/f'{code}.json'
        if not path.exists():continue
        existing=json.loads(path.read_text(encoding='utf8'))
        by_day={r['FSRQ']:r for r in existing['nav_rows']}
        page=1;total=None;pages=[]
        while page<=20:
            url='https://api.fund.eastmoney.com/f10/lsjz?'+urlencode({
                'fundCode':code,'pageIndex':page,'pageSize':20,
                'startDate':min(gaps[code]),'endDate':max(gaps[code])})
            try:
                raw=read(url,f'https://fundf10.eastmoney.com/jjjz_{code}.html')
                data=json.loads(raw)
                batch=(data.get('Data') or {}).get('LSJZList')
                if not isinstance(batch,list) or not isinstance(data.get('TotalCount'),int):
                    raise ValueError('invalid EM NAV response')
                if total is None:total=data['TotalCount']
                if total!=data['TotalCount']:raise ValueError('pagination total changed')
                evidence=OUT/f'{code}-p{page}.json'
                evidence.write_text(json.dumps({'url':url,'retrieved_at_utc':datetime.now(timezone.utc).isoformat(),
                                                'sha256':hashlib.sha256(raw.encode('utf8')).hexdigest(),
                                                'response':data},ensure_ascii=False),encoding='utf8')
                pages.append(url)
                for row in batch:
                    day=row.get('FSRQ');value=row.get('DWJZ')
                    if day in by_day:
                        if value and by_day[day].get('DWJZ')!=value:
                            conflicts.append({'code':code,'date':day,'old':by_day[day]['DWJZ'],'new':value})
                        continue
                    if day in gaps[code] and value:
                        by_day[day]={**row,'source_url':url}
                        added.append({'code':code,'date':day,'nav':value,'source':url})
                if page*20>=total:break
                page+=1
            except Exception as error:
                errors.append({'code':code,'page':page,'error':str(error)[:200]})
                break
        if pages and not any(c['code']==code for c in conflicts):
            existing['nav_rows']=sorted(by_day.values(),key=lambda r:r['FSRQ'],reverse=True)
            existing['nav_sources']=list(dict.fromkeys(existing.get('nav_sources',[])+pages))
            existing['nav_total_count']=len(existing['nav_rows'])
            path.write_text(json.dumps(existing,ensure_ascii=False,indent=2),encoding='utf8')
    result={'checked_codes':len(gaps),'new_nav_rows':len(added),'added':added,'conflicts':conflicts,'errors':errors,
            'note':'Only exact code/date missing records are added. Existing values are never overwritten.'}
    (ROOT/'nav-refresh-audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({'codes':len(gaps),'added':len(added),'conflicts':len(conflicts),'errors':len(errors)},ensure_ascii=False))


if __name__=='__main__':main()
