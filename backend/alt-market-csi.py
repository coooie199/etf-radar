"""Batch official CSI gaps using a multi-day window with explicit dates and code."""
from pathlib import Path
import json,time,requests,hashlib,argparse
from decimal import Decimal as D
from datetime import date,datetime,timedelta,timezone
from build_rolling_radar import load_mappings
ROOT=Path(__file__).resolve().parent
def read(n):return json.loads((ROOT/n).read_text(encoding='utf8'))
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--as-of');args=ap.parse_args()
    target=args.as_of or read('rolling-radar-5d.json')['snapshots'][-1]['as_of']
    end=target.replace('-','');beg=(date.fromisoformat(target)-timedelta(days=35)).strftime('%Y%m%d')
    days=[s.replace('-','') for s in sorted(set(d for d in read('trading-calendar-secondary.json')['dates'] if d<=target))[-6:]]
    if len(days)!=6 or days[-1]!=end:raise ValueError('Expected known trading day')
    catalog={r['code']:r for r in read('all-index-catalog.json')['records']}
    em=read('alt-market-candidates.json')
    ignored={r['code'] for r in em['records']} if em['as_of']==target else set()
    groups={code:rows[0] for code,rows in load_mappings()[0].items() if rows[0]['provider']=='CSI' and code in catalog and code not in ignored and
         not {days[0],days[-1]}.issubset({q['tradeDate'] for q in catalog[code]['points'] if q.get('close') is not None})}
    folder=ROOT/'alt-market-evidence'/target;folder.mkdir(parents=True,exist_ok=True)
    out={'as_of':target,'requested_indices':len(groups),'records':[],'issues':[],'rule':'official CSI, exact code and provider name, positive close, no conflict with archived CSI same dates'}
    def save():
        dest=ROOT/'alt-csi-candidates.json'
        tmp=dest.with_suffix('.tmp')
        tmp.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8');tmp.replace(dest)
    sess=requests.Session()
    for n,code in enumerate(groups):
        url='https://www.csindex.com.cn/csindex-home/perf/index-perf?indexCode='+code+'&startDate='+beg+'&endDate='+end
        path=folder/('csi-'+code+'.json')
        res={'code':code,'source':url,'source_kind':'csi_official','provider':'CSI','name':groups[code]['index_name'],'evidence_file':str(path.relative_to(ROOT)).replace(chr(92),'/')}
        try:
            if not path.exists():
                time.sleep(.8)
                r=sess.get(url,timeout=10,headers={'User-Agent':'Mozilla/5.0','Referer':'https://www.csindex.com.cn/'})
                if r.status_code in (403,429):
                    out['issues'].append({**res,'error':'HTTP '+str(r.status_code)})
                    out['deferred']=list(groups)[n+1:]
                    break
                r.raise_for_status();obj=r.json()
                if obj.get('data'):path.write_bytes(r.content)
            else:obj=json.loads(path.read_bytes())
            if not obj.get('data'):raise ValueError('empty CSI')
            res.update(retrieved_at_utc=datetime.fromtimestamp(path.stat().st_mtime,timezone.utc).isoformat(),sha256=hashlib.sha256(path.read_bytes()).hexdigest())
            known={q['tradeDate']:q for q in catalog[code]['points'] if q.get('close') is not None}
            prices={};last=known[max(known)]
            for p in obj['data']:
                d=p['tradeDate'];v=D(str(p['close']))
                if d in prices or not v.is_finite() or v<=0 or p['indexCode']!=code or p['indexNameCnAll']!=last['indexNameCnAll']:raise ValueError('identity or price mismatch')
                if d in known and D(str(known[d]['close']))!=v:raise ValueError('conflicting official price')
                prices[d]=p
            overlap=sorted(set(known)&set(prices));res.update(overlap_dates=overlap,max_abs_difference='0',quote_name=last['indexNameCn'],quote_code=code)
            points=[prices[d] for d in days if d in prices and d not in known]
            if not points:raise ValueError('no new dates')
            out['records'].append({**res,'points':points})
        except Exception as e:out['issues'].append({**res,'error':str(e)[-150:]})
        if n%10==0:save();print(n+1,len(out['records']),len(out['issues']),flush=True)
    save();print(len(out['records']),len(out['issues']),len(out.get('deferred',[])))
if __name__=='__main__':main()
