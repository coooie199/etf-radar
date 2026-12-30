"""Recover mappings only when archived official CSI product lists name the ETF code."""
import json
from build_universe import ROOT
def main():
    read=lambda p:json.loads(p.read_text(encoding='utf8'))
    path=ROOT/'official-mappings.json';mapped=read(path)
    known={r['code'] for r in mapped['records']}
    universe={r['code']:r for r in read(ROOT/'universe.json')['universe']}
    indices={r['indexCode']:r for r in read(ROOT/'exchange/csi-full-list.json')['data']}
    candidates={}
    for p in (ROOT/'industry-raw').glob('products-*.json'):
        index_code=p.stem[len('products-'):]
        if index_code not in indices:continue
        for product in read(p).get('data',[]):
            code=product.get('productCode')
            if code in known or code not in universe or product.get('fundType')!='ETF':continue
            candidates.setdefault(code,[]).append((index_code,product))
    added=[];conflicts=[]
    for code,choices in candidates.items():
        if len(choices)!=1:
            conflicts.append({'code':code,'index_codes':[r[0] for r in choices]});continue
        index_code,product=choices[0];index=indices[index_code]
        mapped['records'].append({**universe[code],'official_index_code':index_code,
            'index_name':index['indexName'],'index_metadata':index,'product':product,
            'source':'https://www.csindex.com.cn/csindex-home/index-list/queryByIndexCode/'+index_code,
            'mapping_status':'official_archived_product_list','effective_from':None,'effective_to':None,
            'historical_membership':'not_yet_verified'})
        added.append(code)
    path.write_text(json.dumps(mapped,ensure_ascii=False,indent=2),encoding='utf8')
    (ROOT/'cached-mapping-reconciliation.json').write_text(json.dumps({'added':added,'conflicts':conflicts},indent=2),encoding='utf8')
    print(json.dumps({'added':added,'conflict_count':len(conflicts)}))
if __name__=='__main__':main()
