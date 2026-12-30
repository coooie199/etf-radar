"""以中证官方的指数-产品清单映射ETF，不以基金简称猜测。"""
import json
from concurrent.futures import ThreadPoolExecutor,as_completed
from build_universe import cached,ROOT

def one(index):
    code=index['indexCode'];url='https://www.csindex.com.cn/csindex-home/index-list/queryByIndexCode/'+code
    data=cached('products-'+code,url,'https://www.csindex.com.cn/')
    return index,data.get('data') or []
def main():
    indices=json.loads((ROOT/'exchange/csi-full-list.json').read_text(encoding='utf8'))['data']
    universe={x['code']:x for x in json.loads((ROOT/'universe.json').read_text(encoding='utf8'))['universe']}
    candidates=[i for i in indices if i['ifTrackedEn']=='Yes'];mappings=[];errors=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures={pool.submit(one,i):i['indexCode'] for i in candidates}
        for n,f in enumerate(as_completed(futures),1):
            try:
                index,products=f.result()
                for product in products:
                    if product['productCode'] in universe and product['fundType']=='ETF':
                        mappings.append({**universe[product['productCode']],'official_index_code':index['indexCode'],'index_name':index['indexName'],'index_metadata':index,'product':product,'source':'https://www.csindex.com.cn/csindex-home/index-list/queryByIndexCode/'+index['indexCode'],'mapping_status':'official_current','effective_from':None,'effective_to':None,'historical_membership':'not_yet_verified'})
            except Exception as e:errors.append({'index':futures[f],'error':str(e)})
            if n%50==0:print('official mappings',n,'/',len(candidates),'ETF matches',len(mappings),flush=True)
    duplicates={c for c in universe if sum(m['code']==c for m in mappings)>1}
    report={'records':[m for m in mappings if m['code'] not in duplicates],'conflicts':sorted(duplicates),'errors':errors}
    (ROOT/'official-mappings.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print('DONE',len(report['records']),'conflicts',len(duplicates),flush=True)
if __name__=='__main__':main()
