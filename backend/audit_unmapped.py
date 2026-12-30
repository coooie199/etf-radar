"""列出未被当前中证产品接口映射的ETF，保留二级来源提示而不猜代码。"""
import json
from collections import Counter
from build_universe import ROOT

def main():
    universe=json.loads((ROOT/'universe.json').read_text(encoding='utf8'))['universe']
    mapped={x['code'] for x in json.loads((ROOT/'official-mappings.json').read_text(encoding='utf8'))['records']}
    profiles={x['code']:x for x in json.loads((ROOT/'mapping-candidates.json').read_text(encoding='utf8'))['records']}
    records=[]
    for fund in universe:
        if fund['code'] in mapped:continue
        profile=profiles.get(fund['code'],{})
        kind=profile.get('fund_type')
        group=('active_equity_no_tracking_index' if kind in ('指数型-股票','指数型-海外股票') and '无跟踪标的' in (profile.get('tracking_name') or '')
               else 'stock_related_candidate' if kind in ('指数型-股票','指数型-海外股票') else 'other_or_review')
        records.append({'code':fund['code'],'name':fund['name'],'exchange':fund['exchange'],
                        'exchange_type':fund['exchange_type'],'secondary_fund_type':kind,
                        'secondary_tracking_name':profile.get('tracking_name'),
                        'secondary_source':profile.get('source'),'candidate_group':group,
                        'official_index_code':None,'verification':'requires_official_source'})
    summary={'unmapped_total':len(records),'candidate_groups':dict(Counter(x['candidate_group'] for x in records)),
             'fund_types':dict(Counter(x['secondary_fund_type'] for x in records))}
    (ROOT/'unmapped-etf-audit.json').write_text(json.dumps({'summary':summary,'records':records},ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(summary,ensure_ascii=False))

if __name__=='__main__':main()
