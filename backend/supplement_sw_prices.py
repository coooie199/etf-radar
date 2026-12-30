"""Fill only exact missing SW index closes from official daily analysis reports."""
import hashlib,json
from datetime import datetime,timezone
from decimal import Decimal as D
from pathlib import Path
import requests
ROOT=Path(__file__).resolve().parent
def main():
    read=lambda n:json.loads((ROOT/n).read_text(encoding='utf8'))
    data=read('sw-industry-price-history.json');start,end=data['range']
    days=[d for d in read('trading-calendar-secondary.json')['dates'] if start<=d<=end]
    by_code={r['code']:r for r in data['records']};holes=sorted({d for r in by_code.values() for d in days if d not in r['prices']})
    folder=ROOT/'industry-prices/daily-analysis';folder.mkdir(exist_ok=True);added=[];errors=[];sources=[]
    for day in holes:
        url='https://www.swsresearch.com/institute-sw/api/index_analysis/index_analysis_report/'
        params={'page':1,'page_size':1000,'index_type':'一级行业','start_date':day,'end_date':day,'type':'DAY','swindexcode':'all'}
        path=folder/(day+'.json')
        try:
            if path.exists():raw=path.read_bytes()
            else:
                response=requests.get(url,params=params,headers={'User-Agent':'Mozilla/5.0'},verify=str(ROOT/'industry-exposure/pit-seed/sws-ca-bundle.pem'),timeout=25)
                response.raise_for_status();raw=response.content;path.write_bytes(raw)
            body=json.loads(raw)['data'];rows=body['results']
            if len(rows)!=body['count']:raise ValueError('Incomplete daily report pagination')
            selected={}
            for row in rows:
                code=str(row['swindexcode']);date=row['bargaindate'][:10]
                if date!=day:raise ValueError('Economic date mismatch')
                if code not in by_code:continue
                value=D(str(row['closeindex']))
                if not value.is_finite() or value<=0:raise ValueError('Invalid close')
                if code in selected:raise ValueError('Duplicate code/date')
                selected[code]=str(value)
                existing=by_code[code]['prices'].get(day)
                if existing is not None and D(existing)!=value:raise ValueError('Official trend vs analysis close conflict: '+code)
            source={'date':day,'source':requests.Request('GET',url,params=params).prepare().url,'sha256':hashlib.sha256(raw).hexdigest(),'observed_at':datetime.now(timezone.utc).isoformat()}
            sources.append(source)
            for code,value in selected.items():
                if day not in by_code[code]['prices']:
                    by_code[code]['prices'][day]=value
                    by_code[code].setdefault('supplement_sources',{})[day]=source
                    added.append({'code':code,'date':day,'close':value})
        except Exception as error:errors.append({'date':day,'error':str(error)})
    remaining=[{'code':r['code'],'date':d} for r in by_code.values() for d in days if d not in r['prices']]
    audit={'added_records':added,'requested_dates':holes,'sources':sources,'errors':errors,'remaining':remaining,'method':'exact code/date official daily report; no price carry or current weights'}
    (ROOT/'sw-price-supplement-audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf8')
    (ROOT/'sw-industry-price-history.json').write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    print({'added':len(added),'remaining':len(remaining),'errors':len(errors)})
if __name__=='__main__':main()
