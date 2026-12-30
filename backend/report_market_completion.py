"""Reconcile quote endpoints without overwriting any missing SW close."""
import json,csv,sqlite3
from pathlib import Path
from collections import Counter
from decimal import Decimal as D
from index_price_sources import NAMES

ROOT=Path(__file__).resolve().parent
OUT=ROOT.parent/'reports'
def read(n):return json.loads((ROOT/(n+'.json')).read_text(encoding='utf8'))
def reason(errors):
    text=str(errors)
    if 'overlap_check_failed' in text:return '重合日价格偏差超限，待核指数版本'
    if 'name_requires_review' in text or 'Wrong code or name' in text:return '名称或代码未匹配，待核版本'
    if 'market_or_code_conflict' in text:return '市场或代码不符'
    if '403' in text or '429' in text or 'deferred' in text:return '来源访问受限，未取得合格替代点位'
    if 'ProxyError' in text or 'Timeout' in text or 'Connection' in text:return '补源连接中断，未取得合格点位'
    return '未取得同日可核实收盘点'

def build():
    latest=read('rolling-radar-5d')['snapshots'][-1]
    start,end=latest['baseline_date'],latest['as_of']
    alt=read('index-close-supplements')
    supplied={(r['code'],r['date']):r for r in alt['records']}
    with sqlite3.connect(ROOT/'history.sqlite') as db:
        prices={(c,d):p for c,d,p in db.execute('select code,date,close from idx where date in (?,?)',(start,end))}
    detail=[];used={};before=0;orig_gaps=0;added=0
    for g in latest['groups']:
        c=g['index_code'];kind=g['index_provider'];errors=[]
        if kind=='CNI':
            data=read('industry-raw/cni-index/'+c)['response']['data']
            t,k=data['item'].index('timestamp'),data['item'].index('close')
            for x in data['data']:
                if x[t] in (start,end):prices[c,x[t]]=str(x[k])
        item={'代码':c,'指数':g['index_name'],'提供方':kind,'基期':start,'观察日':end,'可绘制':int(g['complete'])}
        for label,d in [('基期',start),('期末',end)]:
            row=supplied.get((c,d)) if kind=='CSI' else None
            if row:
                used.setdefault(c,{})[d]=NAMES[row['kind']]
                assert D(row['close'])==D(prices[c,d])
            if kind=='CSI' and (c,d) not in prices:errors.append(d+' '+reason(alt['issues'].get(c,{})))
            item[label+'来源']=NAMES[row['kind']] if row else (NAMES[kind] if kind=='CNI' or (c,d) in prices else '缺失')
            item[label+'收盘点']=prices.get((c,d),'')
            item[label+'补采证据']=row['evidence'] if row else ''
        if g['complete'] and c not in used:before+=1
        if g['complete'] and c in used:added+=1
        if kind=='CSI' and (errors or c in used):orig_gaps+=1
        item['待核原因']=' / '.join(errors or g['missing_reasons'])
        if g['complete']:
            pct=(D(prices[c,end])/D(prices[c,start])-1)*100
            assert abs(pct-D(str(g['index_return_pct'])))<D('0.00000001')
        item['五日涨跌幅%']=g['index_return_pct']
        detail.append(item)
    assert before+added==latest['complete_groups']
    with (OUT/'index-quote-coverage.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(detail[0]));w.writeheader();w.writerows(detail)

    history=read('disclosed-industry-history')['snapshots']
    sw={r['code']:r['prices'] for r in read('sw-industry-price-history')['records']}
    est=read('sw-previous-close-estimates')
    approx={(r['code'],r['date']):r for r in est['records']}
    refs={};gaps=[];refrows=[]
    for s in history:
        for r in s['sector_rows']:
            if r['index_return_pct'] is not None:continue
            c=r['sector_index_code'];days=[s['baseline_date'],s['as_of']]
            if s['as_of'] not in gaps:gaps.append(s['as_of'])
            missing=[d for d in days if d not in sw.get(c,{})]
            if len(missing)!=1 or (c,missing[0]) not in approx:continue
            info=approx[c,missing[0]]
            a,b=[D(sw[c].get(d,info['estimated_close'])) for d in days]
            pct=str((b/a-1)*100)
            refs.setdefault(days[1],{})[c]={'pct':pct,'missing':missing[0],'via':info['evidence_date']}
            refrows.append([days[1],days[0],c,r['label'],missing[0],info['estimated_close'],info['evidence_date'],pct,info['raw_file']])
    with (OUT/'sw-estimated-returns.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['观察日','基期','申万代码','行业','缺点日期','反推点位','依据日期','事后参考涨跌幅%','原始证据']);w.writerows(refrows)
    pool={g['index_code'] for g in latest['groups'] if g['index_provider']=='CSI'}
    sources=Counter(NAMES[r['kind']] for r in supplied.values() if r['date'] in latest['dates'] and r['code'] in pool)
    data=dict(day=end,start=start,groups=len(detail),complete=latest['complete_groups'],before=before,added=added,
              original_price_gaps=orig_gaps,sources=dict(sources),used=used,sw_reference=refs,sw_gaps=gaps,
              windows=len(history),strict_prices=len(history)-len(gaps),validation=est['validation'])
    payload=json.dumps(data,ensure_ascii=False)
    (ROOT/'market-completion.json').write_text(payload,encoding='utf8')
    (ROOT.parent/'data/generated/market-completion.js').write_text('window.MARKET_COMPLETION='+payload+';',encoding='utf8')
    print({k:v for k,v in data.items() if k not in ('used','sw_reference','validation')})
    return data
if __name__=='__main__':build()
