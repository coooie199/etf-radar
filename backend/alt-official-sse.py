"""Supplement CSI closes with direct SSE and SZSE daily prices."""
import argparse,json,time,hashlib
from datetime import datetime,timezone
from decimal import Decimal as D, ROUND_HALF_UP
from pathlib import Path
import requests
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(__file__).resolve().parent
read=lambda file:json.loads((ROOT/file).read_text(encoding="utf8"))
def rounded(v):return D(str(v)).quantize(D('.01'),rounding=ROUND_HALF_UP)
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--day',default='20261228')
    p.add_argument('--szse',action='store_true')
    args=p.parse_args()
    end=args.day.replace('-','')
    calendar=[x.replace('-','') for x in read('trading-calendar-secondary.json')['dates'] if x.replace('-','')<=end]
    assert calendar[-1]==end
    window=calendar[-6:]
    catalog={r['code']:r for r in read('all-index-catalog.json')['records']}
    groups=read('rolling-radar-5d.json')['snapshots'][-1]['groups']
    codes=sorted({g['index_code'] for g in groups if g['index_provider']=='CSI' and g['index_code'].startswith('399' if args.szse else '000')})
    out=ROOT/('alt-official-szse' if args.szse else 'alt-official-sse')/end;out.mkdir(exist_ok=True,parents=True)
    def fetch(code):
        ref={r['tradeDate']:r for r in catalog[code]['points'] if r['indexCode']==code}
        if all(x in ref for x in window):return None
        url='https://yunhq.sse.com.cn:32042/v1/sh1/dayk/'+code+'?select=date,open,high,low,close,volume&begin=-24&end=-1'
        if args.szse:url='https://www.szse.cn/api/market/ssjjhq/getHistoryData?cycleType=32&marketId=1&code='+code
        file=out/(code+'.json');record=dict(code=code,source=url,evidence_file=file.relative_to(ROOT).as_posix())
        try:
            if not file.exists():
                time.sleep(.45)
                resp=requests.get(url,headers={'Referer':'https://www.szse.cn/' if args.szse else 'https://www.sse.com.cn/'},timeout=12)
                resp.raise_for_status()
                file.write_bytes(resp.content)
            raw=file.read_bytes();doc=json.loads(raw,parse_float=D)
            if args.szse:
                doc=doc['data']
                assert doc['code']==code and doc['name'] in {r['indexNameCn'] for r in ref.values()},'Wrong code or name'
                bars=doc['picupdata']
                prices={x[0].replace('-',''):x[2] for x in bars}
            else:
                assert doc.get('code')==code and doc['kline'],'Missing exact symbol'
                bars=doc['kline']
                prices={str(x[0]):x[4] for x in bars}
            assert len(prices)==len(bars) and all(D(c)>0 for c in prices.values()),'duplicate or invalid bars'
            common=sorted(set(prices)&set(ref))
            assert len(common)>=3,'Not enough checks against CSI'
            errors=[(k,str(prices[k]),str(ref[k]['close'])) for k in common if rounded(prices[k])!=rounded(ref[k]['close'])]
            assert not errors,errors
            points=[dict(indexCode=code,tradeDate=d,close=float(rounded(prices[d])),exchange_close_raw=str(prices[d])) for d in window if d not in ref and d in prices]
            assert points,'No new exact-day prices'
            record.update(name=ref[common[-1]]['indexNameCn'],points=points,common_dates=common,sha256=hashlib.sha256(raw).hexdigest(),downloaded_at=datetime.fromtimestamp(file.stat().st_mtime,timezone.utc).isoformat(),price_source='SSE official daily close rounded half up to two decimals')
            if args.szse:record['price_source']='SZSE official daily close two decimals'
        except Exception as exc:record['error']=str(exc)[:250]
        return record
    with ThreadPoolExecutor(max_workers=3) as pool:results=[v for v in pool.map(fetch,codes) if v]
    items=[r for r in results if 'points' in r];errors=[r for r in results if 'error' in r]
    payload=dict(records=items,errors=errors,window=window)
    (ROOT/('alt-official-szse-candidates.json' if args.szse else 'alt-official-candidates.json')).write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf8')
    print(len(items),sum(len(r['points']) for r in items),len(errors),[(r['code'],r['error']) for r in errors][:4])
if __name__=='__main__':main()
