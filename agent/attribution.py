"""Reproducible flow drivers, distinct day/window views, and cited context drafts."""
import json,sqlite3,sys,threading
from collections import defaultdict
from decimal import Decimal as D
from pathlib import Path
from .core import read,save,sha,now
LOCK=threading.RLock()
def synchronized(fn):
    def wrapped(*args,**kwargs):
        with LOCK:return fn(*args,**kwargs)
    return wrapped

def build(root):
    root=Path(root);b=root/'backend';inputs=['latest-industry-estimate.json','latest-industry-drilldown.json','sw-industry-price-history.json']
    data=read(b/inputs[0]);drill=read(b/inputs[1]);prices=read(b/inputs[2])
    day,previous=data['as_of'],data['dates'][-2]
    snap=next(s for s in drill['snapshots'] if s['as_of']==day)
    funds={r['etf_code']:r for r in data['fund_details']};weights={r['provider']+':'+r['index_code']:r for r in data['index_weight_details']}
    sys.path.insert(0,str(b))
    from event_rules import split_factors
    factors=split_factors();daily={};lines={};raw_sources=[]
    with sqlite3.connect(b/'history.sqlite') as db:
        for code,f in funds.items():
            shares={d:(D(v),s) for d,v,s in db.execute('select date,shares,source from shares where code=? and date in (?,?)',(code,previous,day))}
            nav=db.execute('select nav,source from nav where code=? and date=?',(code,day)).fetchone()
            if len(shares)!=2 or nav is None:raise ValueError('可比样本缺当日输入 '+code)
            factor=factors.get((code,day),D(1));cash=(shares[day][0]-shares[previous][0]*factor)*D(nav[0]);daily[code]=cash
            lines[code]={'code':code,'name':f['name'],'flow_cny':str(cash),'five_day_flow_cny':f['flow_cny'],
                'index_identity':f['index_identity'],'shares_before':str(shares[previous][0]),'shares_after':str(shares[day][0]),
                'split_factor':str(factor),'unit_nav':nav[0],'nav_date':day,
                'sources':{'shares_before':shares[previous][1],'shares_after':shares[day][1],'NAV':nav[1]}}
    edges=defaultdict(list)
    for code,values in snap['funds']:
        fund=funds[code];target=weights[fund['index_identity']]
        for pos,flow,base in values:
            label=drill['sectors'][pos];weight=D(target['sector_weights_pct'][label])/100
            edges[label].append({'code':code,'name':fund['name'],'index_identity':fund['index_identity'],
                'five_day_flow_cny':flow,'day_flow_cny':str(daily[code]*weight),'weight_pct':str(weight*100)})
    sw={r['sector']:r for r in prices['records']};facts=[];sectors=[]
    for row in data['sector_rows']:
        label=row['label'];members=edges[label]
        total=sum((D(r['five_day_flow_cny']) for r in members),D(0))
        if row['flow_cny'] is not None and abs(total-D(row['flow_cny']))>D('.01'):raise ValueError('行业贡献不守恒 '+label)
        day_cash=sum((D(r['day_flow_cny']) for r in members),D(0));point=sw.get(label,{}).get('prices',{})
        day_return=str((D(point[day])/D(point[previous])-1)*100) if day in point and previous in point else None
        entry={'id':'sector:'+label,'sector':label,'five_day_flow_cny':row['flow_cny'],'day_flow_cny':str(day_cash) if members else None,
            'five_day_return_pct':row['index_return_pct'],'day_return_pct':day_return,'flow_ratio_pct':row['flow_ratio_pct'],
            'etf_count':len(members),'members':members,'drivers':{},'citation':{'file':'backend/latest-industry-estimate.json',
                'as_of':day,'sector':label,'sha256':sha((b/inputs[0]).read_bytes())}}
        for view,field in [('day','day_flow_cny'),('five_day','five_day_flow_cny')]:
            ranked=sorted(members,key=lambda r:D(r[field]));positive=[r for r in ranked if D(r[field])>0];negative=[r for r in ranked if D(r[field])<0]
            gross_in=sum((D(r[field]) for r in positive),D(0));gross_out=sum((D(r[field]) for r in negative),D(0))
            gross=gross_in-gross_out
            top=sorted(members,key=lambda r:abs(D(r[field])),reverse=True)[:3]
            entry['drivers'][view]={'gross_in_cny':str(gross_in),'gross_out_cny':str(gross_out),
                'top_in':list(reversed(positive[-3:])),'top_out':negative[:3],
                'top3_abs_contribution_pct':str(sum((abs(D(r[field])) for r in top),D(0))/gross*100) if gross else None}
        sectors.append(entry)
    sectors.sort(key=lambda r:D(r['five_day_flow_cny'] or '0'),reverse=True)
    positives=[r for r in sectors if D(r['five_day_flow_cny'] or '0')>0];negatives=list(reversed([r for r in sectors if D(r['five_day_flow_cny'] or '0')<0]))
    def describe(row):
        amount=D(row['five_day_flow_cny'])/10**8;ret='缺失' if row['five_day_return_pct'] is None else f"{D(row['five_day_return_pct']):+.2f}%"
        driver=row['drivers']['five_day'];top=driver['top_in'] if amount>0 else driver['top_out']
        names='、'.join(f"{r['name']}（{r['code']}）贡献{D(r['five_day_flow_cny'])/10**8:+.2f}亿元" for r in top[:2])
        return f"{row['sector']}五日申赎敞口{amount:+.2f}亿元，行业五日涨跌{ret}。"+(f"其中{names}。" if names else '')
    narrative=[describe(r) for r in positives[:3]+negatives[:3]]
    if not negatives:narrative.append('本次已识别行业中没有五日净流出行业，未将较小正流入写成流出。')
    input_daily=sum(daily.values(),D(0));known_day=sum((D(r['day_flow_cny']) for r in sectors if r['day_flow_cny'] is not None),D(0))
    provenance=[{'file':'backend/'+n,'sha256':sha((b/n).read_bytes())} for n in inputs]
    facts={'as_of':day,'previous_date':previous,'baseline_date':data['baseline_date'],'dates':data['dates'],
        'generated_at':now(),'method':data['method'],'sectors':sectors,'funds':list(lines.values()),'narrative':narrative,
        'totals':{'five_day_input_cny':data['input_flow_cny'],'five_day_known_cny':data['allocated_sector_flow_cny'],
                  'five_day_unknown_cny':data['unknown_flow_cny'],'day_input_cny':str(input_daily),
                  'day_known_cny':str(known_day),'day_unknown_cny':str(input_daily-known_day)},
        'coverage':{'cash_etfs':len(funds),'weighted_etfs':data['weighted_etf_count'],'weight_dates':data['weight_date_range']},
        'provenance':provenance,'limitations':['当日数据仅含五日输入完整的可比样本，非当日全市场。',
          '行业金额是按指数成分权重拆分的ETF申赎敞口，指数权重代理真实持仓。',
          '贡献解释指算术分解，不能识别真实账户、国家队或同一笔钱从何处转入。',
          '新闻仅为窗口内背景，原因假设需审核，不能由时间同时发生推出因果。']}
    from .rules_framework import report_sections
    facts['framework']=report_sections(facts)
    # Stable fingerprint excludes wall clock. Each model or publication pins this version.
    facts['version']=sha(json.dumps({k:v for k,v in facts.items() if k!='generated_at'},sort_keys=True,ensure_ascii=False).encode())
    save(b/'agent-attribution-facts.json',facts)
    return facts

def markdown(facts):
    t=facts['totals'];lines=['# 每日资金归因草稿','',f"观察日 {facts['as_of']}，基期 {facts['baseline_date']}，上个交易日 {facts['previous_date']}。",'',
        '## 数字事实与贡献分解','',
        f"可比样本当日净申赎 {D(t['day_input_cny'])/10**8:+.4f} 亿元，五日净申赎 {D(t['five_day_input_cny'])/10**8:+.4f} 亿元。",
        f"五日已识别行业敞口 {D(t['five_day_known_cny'])/10**8:+.4f} 亿元，未分配 {D(t['five_day_unknown_cny'])/10**8:+.4f} 亿元。",'']
    lines+=['- '+s for s in facts['narrative']]
    lines+=['','## 31行业逐项数据','','|行业|当日敞口亿元|五日敞口亿元|当日涨跌|五日涨跌|ETF数|','|---|---:|---:|---:|---:|---:|']
    for r in facts['sectors']:
        def number(v,scale=1):return '缺失' if v is None else f'{D(v)/scale:+.4f}'
        lines.append('|'+ '|'.join([r['sector'],number(r['day_flow_cny'],10**8),number(r['five_day_flow_cny'],10**8),number(r['day_return_pct']),number(r['five_day_return_pct']),str(r['etf_count'])])+'|')
    lines+=['','## 价流关系与贡献结构','',facts['framework']['note'],'']
    lines+=['- '+r['text'] for r in facts['framework']['sector_interpretations']]
    lines+=['','## 原因假设','','脚本只输出可计算的贡献和价流关系。无已审核外部证据时，经济原因留空。','',
        '## 数据与版本','',f"版本 {facts['version']}。行业数值及逐ETF来源见[事实包](../backend/agent-attribution-facts.json)。"]
    lines+=['- '+p['file']+' SHA256 '+p['sha256'] for p in facts['provenance']]
    lines+=['','## 覆盖与限制','']+['- '+v for v in facts['limitations']]
    return '\n'.join(lines)

@synchronized
def generate(root):
    facts=build(root);root=Path(root)
    (root/'reports/DAILY_ATTRIBUTION.md').write_text(markdown(facts),encoding='utf8')
    # Compact offline payload deliberately omits the full member arrays.
    brief={k:v for k,v in facts.items() if k not in ('funds','sectors')}
    brief['sectors']=[{k:v for k,v in s.items() if k!='members'} for s in facts['sectors']]
    path=root/'data/generated/agent-attribution.js'
    path.write_text('window.AGENT_ATTRIBUTION='+json.dumps(brief,ensure_ascii=False,separators=(',',':'))+';',encoding='utf8')
    published=root/'data/generated/agent-published-attribution.js'
    if not published.exists():published.write_text('window.PUBLISHED_ATTRIBUTION=null;',encoding='utf8')
    return facts

if __name__=='__main__':generate(Path(__file__).resolve().parent.parent)
