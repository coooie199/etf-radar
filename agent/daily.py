"""Citation-bearing facts. Causal explanations require separately reviewed news."""
import json
from pathlib import Path
from .core import save,now,sha

def generate(root):
    root=Path(root);backend=root/'backend'
    source=backend/'latest-industry-estimate.json';raw=source.read_bytes();data=json.loads(raw)
    rows=sorted((r for r in data['sector_rows'] if r['flow_cny'] is not None),key=lambda r:float(r['flow_cny']))
    facts=[]
    for r in list(reversed(rows[-3:]))+rows[:3]:
        facts.append({'sector':r['label'],'flow_cny':r['flow_cny'],'return_pct':r['index_return_pct'],
            'etf_count':r['etf_count'],'citation':{'file':'backend/latest-industry-estimate.json',
                'as_of':data['as_of'],'sector':r['label'],'sha256':sha(raw)}})
    result={'as_of':data['as_of'],'baseline_date':data['baseline_date'],'generated_at':now(),
        'kind':'numeric_facts_draft','method':data['method'],'facts':facts,
        'coverage':{'cash_etfs':data['included_etf_count'],'weighted_etfs':data['weighted_etf_count'],
                    'weight_dates':data['weight_date_range'],'unknown_flow_cny':data['unknown_flow_cny']},
        'causal_hypotheses':[],'news_evidence':[],
        'note':'目前仅为数字事实草稿。新闻归因待接模型及对应日期证据，申赎无法识别账户或同一笔资金转移。'}
    save(backend/'agent-daily-facts.json',result)
    folder=root/'reports';lines=['# 每日资金事实草稿','',f"观察日 {data['as_of']}，基期 {data['baseline_date']}。",'',
        '以下为规则生成的数字事实，原因假设暂空。金额基于ETF申赎和成分权重估算。','',
        '|行业|五日敞口（亿元）|行业五日涨跌|ETF数|','|---|---:|---:|---:|']
    for r in facts:
        pct='缺失' if r['return_pct'] is None else f"{float(r['return_pct']):+.2f}%"
        lines.append(f"|{r['sector']}|{float(r['flow_cny'])/1e8:+.4f}|{pct}|{r['etf_count']}|")
    lines.extend(['',f"数据见[逐行业原始计算](../backend/latest-industry-estimate.json)。SHA256 {sha(raw)}。",
        f"资金可算 {data['included_etf_count']} 只，权重可用 {data['weighted_etf_count']} 只。未分配 {float(data['unknown_flow_cny'])/1e8:.4f} 亿元。",
        '流入与流出同时发生无法证明资金从一个行业转到了另一个行业。'])
    (folder/'AGENT_DAILY_FACTS.md').write_text('\n'.join(lines),encoding='utf8')
    return result

if __name__=='__main__':
    root=Path(__file__).resolve().parent.parent
    generate(root)
    from .attribution import generate as attribution
    attribution(root)
