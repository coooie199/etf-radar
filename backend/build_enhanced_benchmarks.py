"""Recognize official enhanced ETF benchmarks without treating them as passive trackers."""
import json
from collections import defaultdict
from build_universe import ROOT
def main():
    read=lambda p:json.loads(p.read_text(encoding='utf8'))
    universe={r['code'] for r in read(ROOT/'universe.json')['universe']}
    candidates=defaultdict(list)
    for path in (ROOT/'industry-raw').glob('products-*.json'):
        code=path.stem[len('products-'):]
        for product in read(path).get('data') or []:
            if product.get('productCode') in universe and product.get('fundType')=='增强ETF':
                candidates[product['productCode']].append({'etf_code':product['productCode'],'index_code':code,
                    'index_name':product.get('indexNameCn'),'provider':'CSI','relation_type':'enhanced_benchmark',
                    'source':'https://www.csindex.com.cn/csindex-home/index-list/queryByIndexCode/'+code,
                    'fund_type_source':'增强ETF','effective_from':None,'historical_validity':'not_verified'})
    records=[rows[0] for rows in candidates.values() if len({r['index_code'] for r in rows})==1]
    conflicts={code:rows for code,rows in candidates.items() if len({r['index_code'] for r in rows})>1}
    (ROOT/'enhanced-benchmark-mappings.json').write_text(json.dumps({'records':records,'conflicts':conflicts,
        'note':'Official product relationship verified; benchmark does not imply passive replication or actual portfolio sector weights.'},ensure_ascii=False,indent=2),encoding='utf8')
    print({'verified_benchmarks':len(records),'conflicts':len(conflicts)})
if __name__=='__main__':main()
