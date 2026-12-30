"""Persist accepted normalized observations as readable monthly CSVs for next run."""
import csv,json,sqlite3,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent;B=ROOT/'backend';S=ROOT/'data/research'
def read(p):return json.loads(p.read_text(encoding='utf8'))
def dump(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,separators=(',',':')),encoding='utf8')
def main():
    db=sqlite3.connect(B/'history.sqlite');sources=read(S/'sources.json')
    for table in ('shares','nav','idx'):
        handles={};columns=[r[1] for r in db.execute('pragma table_info('+table+')')]
        try:
            for row in db.execute('select * from '+table+' order by date,code'):
                row=list(row);source=row[-1];key=hashlib.sha256(str(source).encode()).hexdigest()[:20];sources[key]=source;row[-1]=key;month=row[1][:7]
                if month not in handles:
                    p=S/'observations'/table/(month+'.csv');p.parent.mkdir(parents=True,exist_ok=True);f=p.open('w',encoding='utf8',newline='');w=csv.writer(f);w.writerow(columns);handles[month]=(f,w)
                handles[month][1].writerow(row)
        finally:
            for f,w in handles.values():f.close()
    db.close();dump(S/'sources.json',sources)
    for name in ('universe','share-nav-jump-candidates','sw-industry-price-history','index-close-supplements','unmapped-etf-audit','etf-index-sector-ledger'):
        dump(S/'config'/(name+'.json'),read(B/(name+'.json')))
    catalog=read(B/'all-index-catalog.json')
    for r in catalog['records']:dump(S/'config/index-catalog'/(r['code']+'.json'),r)
    dump(S/'config/all-index-catalog-meta.json',{k:v for k,v in catalog.items() if k!='records'})
    for p in (B/'industry-raw/cni-index').glob('*.json'):
        item=read(p);data=item['response']['data'];positions={v:i for i,v in enumerate(data['item'])}
        dump(S/'cni-prices'/p.name,{'code':p.stem,'name':data.get('indexName'),'source':'https://hq.cnindex.com.cn/market/market/getIndexDailyDataWithDataFormat','points':[{'date':r[positions['timestamp']],'close':r[positions['close']]} for r in data['data']]})
    for p in (B/'profiles').glob('*.json'):dump(S/'config/profiles'/p.name,read(p))
    print('Accepted state persisted as UTF-8 JSON and CSV; raw caches remain ignored.')
if __name__=='__main__':main()
