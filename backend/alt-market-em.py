"""Collect unadjusted CSI index closes into a separate auditable candidate file."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone,timedelta,date
from decimal import Decimal as D
import requests,json,time,hashlib,unicodedata,argparse
ROOT=Path(__file__).resolve().parent
def read(n):return json.loads((ROOT/n).read_text(encoding='utf8'))
def name(s):return ''.join(unicodedata.normalize('NFKC',s or '').split()).upper()
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--as-of');ap.add_argument('--cached-only',action='store_true');args=ap.parse_args()
    radar=read('rolling-radar-5d.json')['snapshots'][-1]
    if args.as_of:
        days=sorted(set(d for d in read('trading-calendar-secondary.json')['dates'] if d<=args.as_of))[-6:]
        if len(days)!=6 or days[-1]!=args.as_of:raise ValueError('Expected known trading day')
        radar={'as_of':args.as_of,'dates':days}
    target=radar['as_of'];end=target.replace('-','');beg=(date.fromisoformat(target)-timedelta(days=35)).strftime('%Y%m%d')
    matches={r['code']:r for r in read('all-index-catalog.json')['records']}
    from build_rolling_radar import load_mappings
    ends={s.replace('-','') for s in (radar['dates'][0],radar['dates'][-1])}
    groups={code:rows[0] for code,rows in load_mappings()[0].items()
            if rows[0]['provider']=='CSI' and code in matches and not ends.issubset({q['tradeDate'] for q in matches[code]['points'] if q.get('close') is not None})}
    days={d.replace('-','') for d in radar['dates']}
    folder=ROOT/'alt-market-evidence'/target
    folder.mkdir(exist_ok=True,parents=True)
    def one_source(code,source):
        market='1' if code.startswith('00') else '0' if code.startswith('39') else '2'
        url='https://push2his.eastmoney.com/api/qt/stock/kline/get?secid='+market+'.'+code+'&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61&klt=101&fqt=0&beg='+beg+'&end='+end
        if source=='tencent':
            symbol=('sh' if market=='1' else 'sz')+code
            url='https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param='+symbol+',day,'+datetime.strptime(beg,'%Y%m%d').date().isoformat()+','+target+',60,'
        path=folder/(source+'-'+market+'-'+code+'.json')
        res={'code':code,'source':url,'source_kind':source,'provider':'CSI','expected_market':market,'name':groups[code]['index_name'],'evidence_file':str(path.relative_to(ROOT)).replace(chr(92),'/')}
        try:
            if not path.exists():
                if args.cached_only:raise ValueError('no_cached_response')
                time.sleep(.22)
                response=requests.get(url,headers={'User-Agent':'Mozilla/5.0','Referer':'https://'+url.split('/')[2]+'/'},timeout=8)
                response.raise_for_status()
                obj=response.json()
                path.write_bytes(response.content)
            else:obj=json.loads(path.read_bytes())
            res.update(retrieved_at_utc=datetime.fromtimestamp(path.stat().st_mtime,timezone.utc).isoformat(),sha256=hashlib.sha256(path.read_bytes()).hexdigest())
            raw=obj.get('data')
            if source=='tencent':
                q=(raw or {})[symbol];info=q['qt'][symbol]
                if info[0]!=('1' if market=='1' else '51'):raise ValueError('unexpected_tencent_market')
                raw={'name':info[1],'code':info[2],'market':market,'klines':[','.join(r[:3]) for r in q['day']]}
            if not raw or not raw.get('klines'):raise ValueError('empty_klines')
            res.update(quote_name=raw['name'],quote_code=raw['code'],quote_market=raw['market'])
            if raw['code']!=code or str(raw['market'])!=market:raise ValueError('market_or_code_conflict')
            official={p['tradeDate']:p for p in matches[code]['points'] if p.get('indexCode')==code and p.get('close') is not None}
            last=official[max(official)]
            accepted_names={name(n) for n in (res['name'],last.get('indexNameCn'),last.get('indexNameCnAll')) if n}
            prices={}
            for k in raw['klines']:
                fields=k.split(',');d=date.fromisoformat(fields[0]).strftime('%Y%m%d');v=D(fields[2])
                if not v.is_finite() or v<=0 or d in prices:raise ValueError('invalid_or_duplicate_quote')
                prices[d]=v
            overlap=sorted(set(official)&set(prices))
            worst=max((abs(prices[d]-D(str(official[d]['close']))) for d in overlap),default=None)
            res.update(overlap_dates=overlap,max_abs_difference=str(worst),latest_returned=max(prices))
            if len(overlap)<5 or worst>D('0.01'):raise ValueError('overlap_check_failed')
            if name(raw['name']) not in accepted_names:raise ValueError('name_requires_review')
            fresh=sorted(days.intersection(prices)-set(official))
            if not fresh:raise ValueError('no_new_target_points')
            res['points']=[{'tradeDate':d,'indexCode':code,'close':float(prices[d])} for d in fresh]
        except Exception as e:res['error']=type(e).__name__+': '+str(e)[-145:]
        return res
    def one(code):
        em=one_source(code,'em')
        if not code.startswith(('00','39')) or 'points' in em:return em
        tx=one_source(code,'tencent')
        if 'points' in tx:
            tx['em_error']=em.get('error')
            return tx
        em['secondary']=tx
        return em
    results=[]
    with ThreadPoolExecutor(3) as pool:
        for r in pool.map(one,groups):
            results.append(r)
            if len(results)%40==0:print(len(results),sum('points' in v for v in results),flush=True)
    out={'as_of':target,'requested_indices':len(groups),'rule':'Eastmoney klt101 fqt0 or Tencent day close, exact market, code, normalized provider name, >=5 common closes all within 0.01 of CSI, only missing target dates','records':[r for r in results if 'points' in r],'issues':[r for r in results if 'error' in r]}
    (ROOT/'alt-market-candidates.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    print(len(out['records']),len(out['issues']))
if __name__=='__main__':main()
