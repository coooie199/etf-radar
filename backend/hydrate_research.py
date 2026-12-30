"""Restore ignored runtime inputs from readable, normalized public research data."""
import csv,json,sqlite3,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent;B=ROOT/'backend';SEED=ROOT/'data/research'
def read(p):return json.loads(p.read_text(encoding='utf8'))
def dump(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,separators=(',',':')),encoding='utf8')
def main():
    certificate=SEED/'certificates/sws-ca-bundle.pem'
    if certificate.exists():
        target=B/'industry-exposure/pit-seed/sws-ca-bundle.pem';target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(certificate,target)
    for p in (SEED/'config').rglob('*.json'):
        target=B/p.relative_to(SEED/'config');target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,target)
    for p in (SEED/'cni-prices').glob('*.json'):
        item=read(p);headers=['timestamp','current','high','open','low','close','chg','percent','amount','volume','avg']
        dump(B/'industry-raw/cni-index'/p.name,{'source_url':item['source'],'response':{'data':{'indexCode':item['code'],'indexName':item['name'],'item':headers,'data':[[r['date'],None,None,None,None,r['close'],None,None,None,None,None] for r in item['points']]}}})
    cat=read(B/'all-index-catalog-meta.json');cat['records']=[read(p) for p in (B/'index-catalog').glob('*.json')];dump(B/'all-index-catalog.json',cat)
    dump(B/'historical-report-industry.json',{'holdings_records':[r for p in (SEED/'holdings').glob('*.json') for r in read(p)]})
    sources=read(SEED/'sources.json');db=sqlite3.connect(B/'history.sqlite')
    schemas={'shares':'code TEXT,date TEXT,shares TEXT,exchange TEXT,raw_value TEXT,raw_unit TEXT,conversion TEXT,source TEXT','nav':'code TEXT,date TEXT,nav TEXT,source TEXT','idx':'code TEXT,date TEXT,close TEXT,source TEXT'}
    for table,cols in schemas.items():
        db.execute('CREATE TABLE IF NOT EXISTS '+table+' ('+cols+',PRIMARY KEY(code,date))')
        for p in sorted((SEED/'observations'/table).glob('*.csv')):
            with p.open(encoding='utf8',newline='') as f:
                reader=csv.reader(f);header=next(reader)
                rows=[]
                for row in reader:row[-1]=sources[row[-1]];rows.append(row)
                db.executemany('INSERT OR IGNORE INTO '+table+' VALUES('+','.join('?' for _ in header)+')',rows)
    db.commit()
    sz=[{'code':c,'date':d,'shares':v,'source':s} for c,d,v,s in db.execute("select code,date,shares,source from shares where exchange='SZSE'")]
    dump(B/'szse-shares.json',sz);db.close()
    for name in ('data/generated','reports','backend/industry-raw','backend/audit-evidence','backend/supplements'):(ROOT/name).mkdir(parents=True,exist_ok=True)
    # Reconstitute original calculator output seeds from public lossless shards.
    from public_modules import restore
    restore()
    print('Normalized research inputs restored; no private files needed.')
if __name__=='__main__':main()
