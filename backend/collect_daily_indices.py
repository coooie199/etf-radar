"""Append same-date official CSI and CNI index closes with provenance and checks."""
import argparse
import json
import time
from urllib.error import HTTPError
from datetime import datetime, timezone
from urllib.parse import urlencode

from build_universe import ROOT
from exchange_probe import read


def csi(code,day,pace=0):
    if pace:time.sleep(pace)
    plain=day.replace('-','')
    url='https://www.csindex.com.cn/csindex-home/perf/index-perf?'+urlencode({
        'indexCode':code,'startDate':plain,'endDate':plain})
    data=json.loads(read(url,'https://www.csindex.com.cn/')).get('data')
    if not isinstance(data,list):raise ValueError('invalid CSI response')
    rows=[r for r in data if r.get('tradeDate')==plain and r.get('indexCode')==code and r.get('close')]
    return code,rows,url


def cni(code,day):
    url='https://hq.cnindex.com.cn/market/market/getIndexDailyDataWithDataFormat?'+urlencode({
        'indexCode':code,'startDate':day,'endDate':day,'frequency':'day'})
    payload=json.loads(read(url,'https://www.cnindex.com.cn/'))
    if payload.get('code')!=200:raise ValueError('invalid CNI response')
    data=payload.get('data') or {}
    pos={name:i for i,name in enumerate(data.get('item',[]))}
    rows=[r for r in data.get('data',[]) if r[pos['timestamp']]==day and r[pos['close']]]
    return code,rows,url


def main():
    p=argparse.ArgumentParser();p.add_argument('--date',required=True)
    p.add_argument('--missing-only',action='store_true',help='retry only absent exact-date closes')
    p.add_argument('--tracked-only',action='store_true',help='request only the product radar index universe')
    p.add_argument('--pace-seconds',type=float,default=0.8,help='delay between CSI requests')
    p.add_argument('--budget-seconds',type=float,default=120)
    args=p.parse_args()
    deadline=time.monotonic()+args.budget_seconds if args.tracked_only and args.missing_only else float('inf')
    timed_out=[]
    day=args.date
    catalog_path=ROOT/'all-index-catalog.json'
    catalog=json.loads(catalog_path.read_text(encoding='utf8'))
    plain=day.replace('-','')
    csi_jobs={r['code']:r for r in catalog['records']
              if not args.missing_only or not any(p.get('tradeDate')==plain for p in r['points'])}
    cni_dir=ROOT/'industry-raw'/'cni-index'
    cni_jobs={path.stem:path for path in cni_dir.glob('*.json')
              if not args.missing_only or not any(row[0]==day for row in json.loads(path.read_text(encoding='utf8'))['response']['data']['data'])}
    tracked=None
    if args.tracked_only:
        from build_rolling_radar import load_mappings
        tracked=set(load_mappings()[0])
        csi_jobs={k:v for k,v in csi_jobs.items() if k in tracked}
        cni_jobs={k:v for k,v in cni_jobs.items() if k in tracked}
    errors=[];csi_added=cni_added=0;deferred=[];consecutive_forbidden=0
    csi_codes=list(csi_jobs)
    for n,code in enumerate(csi_codes,1):
        if time.monotonic()>=deadline:
            timed_out.extend('CSI:'+v for v in csi_codes[n-1:])
            break
        try:
            _,rows,url=csi(code,day,args.pace_seconds)
            consecutive_forbidden=0
            if not rows:continue
            item=csi_jobs[code]
            existing={r['tradeDate']:r for r in item['points']}
            if plain in existing:
                if str(existing[plain]['close'])!=str(rows[0]['close']):
                    errors.append({'provider':'CSI','code':code,'error':'existing close conflicts'})
                continue
            item['points'].append(rows[0]);item.setdefault('daily_sources',{})[day]=url
            csi_added+=1
            if csi_added%20==0:
                catalog_path.write_text(json.dumps(catalog,ensure_ascii=False),encoding='utf8')
        except HTTPError as error:
            errors.append({'provider':'CSI','code':code,'error':str(error)[:200]})
            consecutive_forbidden=consecutive_forbidden+1 if error.code==403 else 0
            if error.code==429 or consecutive_forbidden>=5:
                deferred=csi_codes[n:]
                break
        except Exception as error:
            consecutive_forbidden=0
            errors.append({'provider':'CSI','code':code,'error':str(error)[:200]})
        if n%100==0:print('CSI closes',n,'/',len(csi_codes),'errors',len(errors),flush=True)
    for n,(code,path) in enumerate(cni_jobs.items(),1):
        if time.monotonic()>=deadline:
            timed_out.extend('CNI:'+v for v in list(cni_jobs)[n-1:])
            break
        try:
            _,rows,url=cni(code,day)
            if not rows:continue
            item=json.loads(path.read_text(encoding='utf8'))
            data=item['response']['data']
            pos={name:i for i,name in enumerate(data['item'])}
            existing={r[pos['timestamp']]:r for r in data['data']}
            if day in existing:
                if str(existing[day][pos['close']])!=str(rows[0][pos['close']]):
                    errors.append({'provider':'CNI','code':code,'error':'existing close conflicts'})
                continue
            data['data'].append(rows[0]);item.setdefault('daily_sources',{})[day]=url
            path.write_text(json.dumps(item,ensure_ascii=False),encoding='utf8')
            cni_added+=1
        except Exception as error:errors.append({'provider':'CNI','code':code,'error':str(error)[:200]})
    catalog_path.write_text(json.dumps(catalog,ensure_ascii=False),encoding='utf8')
    csi_missing_after=sum(not any(p.get('tradeDate')==plain for p in item['points']) for item in catalog['records'] if tracked is None or item['code'] in tracked)
    cni_missing_after=sum(not any(row[0]==day for row in json.loads(path.read_text(encoding='utf8'))['response']['data']['data'])
                          for path in cni_dir.glob('*.json') if tracked is None or path.stem in tracked)
    status={'date':day,'csi_requested':len(csi_jobs)-len(deferred)-sum(v.startswith('CSI:') for v in timed_out),'csi_added':csi_added,
            'budget_deferred':timed_out,
            'scope':'tracked_radar_indices' if tracked is not None else 'entire_catalogue',
            'cni_requested':len(cni_jobs)-sum(v.startswith('CNI:') for v in timed_out),'cni_added':cni_added,'errors':errors,
            'csi_missing_after':csi_missing_after,'cni_missing_after':cni_missing_after,
            'csi_deferred_rate_limit_codes':deferred,
            'retrieved_at_utc':datetime.now(timezone.utc).isoformat()}
    (ROOT/'daily-index-coverage.json').write_text(json.dumps(status,ensure_ascii=False,indent=2),encoding='utf8')
    out=ROOT/'supplements'/'daily-index';out.mkdir(parents=True,exist_ok=True)
    (out/f'{day}.json').write_text(json.dumps(status,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({k:status[k] for k in ('csi_requested','csi_added','cni_requested','cni_added')},ensure_ascii=False))


if __name__=='__main__':main()
