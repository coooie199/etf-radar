"""Generate date-specific numerical evidence summaries without causal invention."""
import json
from collections import defaultdict
from pathlib import Path

ROOT=Path(__file__).resolve().parent

def read(name):return json.loads((ROOT/name).read_text(encoding='utf8'))
def yi(value):return f'{value/1e8:+.2f}亿元'

def main():
    views=read('sector-crossborder-5d.json')
    etfs=read('rolling-etf-flows.json')
    if [r['as_of'] for r in views['snapshots']]!=[r['as_of'] for r in etfs['snapshots']]:
        raise ValueError('attribution input dates differ')
    weighted=read('latest-industry-estimate.json')
    result=[]
    for v,e in zip(views['snapshots'],etfs['snapshots']):
        day=v['as_of']
        sectors=sorted((dict(r,flow_cny=float(r['flow_cny'])) for r in weighted['sector_rows'] if r['flow_cny'] is not None),key=lambda r:r['flow_cny']) if day==weighted['as_of'] else []
        cross=defaultdict(float)
        for r in v['crossborder_rows']:cross[r['label']]+=r['flow_cny']
        rows=sorted(e['rows'],key=lambda r:r[1])
        facts=[]
        if sectors:
            high=sectors[-1];low=sectors[0]
            facts.append(f'按指数成分权重估算的行业敞口中，{high["label"]}五日净申赎敞口{yi(high["flow_cny"])}，'
                         f'{low["label"]}为{yi(low["flow_cny"])}；它们是指数权重代理估算，不是行业股票实际交易。')
        if rows:
            pos=rows[-1];neg=rows[0]
            facts.append(f'逐只 ETF 中，{etfs["meta"][pos[0]]["name"]}（{pos[0]}）五日净申赎{yi(pos[1])}，'
                         f'{etfs["meta"][neg[0]]["name"]}（{neg[0]}）为{yi(neg[1])}。')
        if cross:
            high=max(cross,key=cross.get);low=min(cross,key=cross.get)
            facts.append(f'跨境与黄金分类中，{high}可计算 ETF 合计{yi(cross[high])}，'
                         f'{low}合计{yi(cross[low])}；缺失 ETF 未计入。')
        result.append({'as_of':day,'method':'deterministic_numeric_summary',
                       'facts':facts,'causal_hypotheses':[],
                       'caution':'A 类流出与 B 类流入不能证明同一笔资金搬移；跨境 ETF 申赎不等于当日资本外流。未核验当日公告或新闻，不生成原因判断。',
                       'data_citations':['rolling-etf-flows.json#'+day,'sector-crossborder-5d.json#'+day]})
    output={'schema_version':1,'status':'numeric_facts_only_no_model_causal_attribution',
            'snapshots':result}
    payload=json.dumps(output,ensure_ascii=False,separators=(',',':'))
    (ROOT/'daily-attribution.json').write_text(payload,encoding='utf8')
    (ROOT.parent/'data'/'generated'/'daily-attribution.js').write_text('window.DAILY_ATTRIBUTION='+payload+';',encoding='utf8')
    print(json.dumps({'snapshots':len(result),'latest':result[-1]['as_of'],'latest_facts':len(result[-1]['facts'])},ensure_ascii=False))

if __name__=='__main__':main()
