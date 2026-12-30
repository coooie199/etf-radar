"""Stage a readable public repository. Never copy raw PDFs, credentials or review DBs."""
import csv,json,re,shutil,sqlite3,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent;B=ROOT/'backend';OUT=ROOT/'repository'
CONFIG='official-mappings cni-reviewed-candidates official-cni-product-mappings enhanced-benchmark-mappings official-hsi-relationships official-nasdaq-relationships additional-provider-relationships official-ftse-product-mappings csi-issuer-extensions verified-target-extensions unmapped-etf-audit etf-index-sector-ledger universe fund-lifecycle-events critical-event-registry corporate-actions corporate-actions-machine-checked share-nav-jump-candidates sw-industry-pit-intervals stock-identity-evidence latest-index-weights sw-industry-price-history sw-industry-exposure weighted-industry-exposure trading-calendar-secondary index-close-supplements archived-industry-weight-snapshots'.split()
CONFIG += 'verified-mapping-changes cni-index-regime-events remaining-mapping-audit'.split()
def read(p):return json.loads(p.read_text(encoding='utf8'))
def dump(p,v):
    p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,separators=(',',':')),encoding='utf8')
def public(v):
    # Remove workstation paths from public metadata, retaining field shape.
    if isinstance(v,dict):return {k:public(x) for k,x in v.items() if k not in ('uploader','uploaded_by','approved_by','reviewer','local_path','raw_text','text_excerpt','excerpt')}
    if isinstance(v,list):return [public(x) for x in v]
    if isinstance(v,str) and re.search(r'(?i)(?<![a-z])(?:[a-z]:[\\/])',v):return 'local-evidence-not-published'
    return v
def main():
    OUT.mkdir(exist_ok=True)
    for folder in ('frontend','tests','agent'):
        target=OUT/folder;target.mkdir(exist_ok=True)
        for p in (ROOT/folder).rglob('*'):
            if p.is_file() and p.suffix in ('.py','.js','.css','.html','.md') and '__pycache__' not in p.parts:
                dest=target/p.relative_to(ROOT/folder);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest)
    (OUT/'backend').mkdir(exist_ok=True)
    for p in B.glob('*.py'):shutil.copyfile(p,OUT/'backend'/p.name)
    shutil.copytree(ROOT/'data/public',OUT/'data/public',dirs_exist_ok=True)
    seed=OUT/'data/research';config=seed/'config'
    for name in CONFIG:
        p=B/(name+'.json')
        if p.exists():dump(config/p.name,public(read(p)))
    for name in ('industry-exposure/stock-sw31.json',):dump(config/name,public(read(B/name)))
    for folder,pattern in [('profiles','*.json'),('industry-exposure','sw-*.json')]:
        for p in (B/folder).glob(pattern):dump(config/folder/p.name,public(read(p)))
    for p in (B/'industry-raw/cni-index').glob('*.json'):
        item=read(p);data=item['response']['data'];positions={v:i for i,v in enumerate(data['item'])}
        dump(seed/'cni-prices'/(p.stem+'.json'),{'code':p.stem,'name':data.get('indexName'),'source':'https://hq.cnindex.com.cn/market/market/getIndexDailyDataWithDataFormat','points':[{'date':r[positions['timestamp']],'close':r[positions['close']]} for r in data['data']]})
    # Public CA certificates contain no private keys; collectors use requests' trust store in cloud.
    dump(config/'historical-holdings/report-plan.json',{'target_codes':read(B/'historical-holdings/report-plan.json')['target_codes']})
    catalog=read(B/'all-index-catalog.json');dump(config/'all-index-catalog-meta.json',{k:public(v) for k,v in catalog.items() if k!='records'})
    for row in catalog['records']:dump(config/'index-catalog'/ (row['code']+'.json'),public(row))
    history=read(B/'historical-report-industry.json');grouped={}
    fields=('etf_code','economic_date','published_date','document_id','source','document_sha256','coverage_kind','reported_stock_weight_pct','reported_foreign_weight_pct','above_100_nav_accounting','weight_units')
    for row in history['holdings_records']:
        item={k:row[k] for k in fields if k in row};item['constituents']=[{k:s[k] for k in ('stock_code','net_asset_weight_pct','identity_name_confirmed') if k in s} for s in row['constituents']]
        grouped.setdefault(row['etf_code'],[]).append(item)
    for code,rows in grouped.items():dump(seed/'holdings'/(code+'.json'),public(rows))
    dump(seed/'holdings-meta.json',{'description':'公开披露持仓的结构化数值；不包含原始报告全文；披露日次日起使用，禁止当前持仓倒填。','reports':sum(map(len,grouped.values())),'etfs':len(grouped)})
    db=sqlite3.connect(B/'history.sqlite');sources={};source_rows={}
    for table in ('shares','nav','idx'):
        columns=[r[1] for r in db.execute('pragma table_info('+table+')')];print(table,columns,flush=True)
        handles={}
        try:
            for row in db.execute('SELECT * FROM '+table+' ORDER BY date,code'):
                row=list(row);source=row[-1];key=hashlib.sha256(str(source).encode()).hexdigest()[:20]
                if key not in sources:sources[key]=public(source)
                row[-1]=key;month=row[1][:7]
                if month not in handles:
                    p=seed/'observations'/table/(month+'.csv');p.parent.mkdir(parents=True,exist_ok=True)
                    handle=p.open('w',encoding='utf8',newline='');writer=csv.writer(handle);writer.writerow(columns);handles[month]=(handle,writer)
                handles[month][1].writerow(row)
        finally:
            for handle,writer in handles.values():handle.close()
    db.close();dump(seed/'sources.json',sources)
    dump(OUT/'data/export-policy.json',{'public':'规范化金融数值、映射和派生结果；来源链接保留','excluded':['原始PDF/HTML','个人信息','人工审批数据库','API密钥','原始网页抓取缓存'],'holdings_are_public_disclosure_values':True})
    for folder in ('docs','reports'):
        (OUT/folder).mkdir(exist_ok=True)
        for p in (ROOT/folder).glob('*.md'):
            # Preserve research documentation, scrub local usernames/absolute work paths.
            text=p.read_text(encoding='utf8');text=re.sub(r'(?<![A-Za-z])[A-Za-z]:[\\/][^\s<>\)"\n]*','local-evidence-not-published',text)
            (OUT/folder/p.name).write_text(text,encoding='utf8')
    print({'files':sum(p.is_file() for p in OUT.rglob('*')),'bytes':sum(p.stat().st_size for p in OUT.rglob('*') if p.is_file())})
if __name__=='__main__':main()
