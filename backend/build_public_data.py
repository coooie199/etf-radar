"""Lossless public JSON shards. Financial values are copied, never recomputed."""
import json,re,hashlib,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent;OUT=ROOT/'data/public'
def dump(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    raw=json.dumps(value,ensure_ascii=False,separators=(',',':')).encode('utf8')
    if b'\xef\xbf\xbd' in raw:raise ValueError('Replacement character in '+str(path))
    path.write_bytes(raw);return len(raw)
def main():
    OUT.mkdir(exist_ok=True);modules={};snapshots={};metadata={};files={}
    from public_modules import current
    modules=current()
    radar=modules['ROLLING_RADAR'];etf=modules['ROLLING_ETF_FLOWS'];last=radar['snapshots'][-1]['as_of']
    for name,data in modules.items():
        if isinstance(data,dict) and isinstance(data.get('snapshots'),list):
            metadata[name]={k:v for k,v in data.items() if k!='snapshots'}
            for snap in data['snapshots']:
                day=snap['as_of'];rel=f'dates/{day}/{name}.json'
                if name=='LATEST_INDUSTRY':continue
                files[rel]=dump(OUT/rel,snap)
            snapshots[name]=f'dates/{{day}}/{name}.json'
        else:
            rel='modules/'+name+'.json';files[rel]=dump(OUT/rel,data)
    for name,data in metadata.items():files['metadata/'+name+'.json']=dump(OUT/'metadata'/(name+'.json'),data)
    latest=modules['LATEST_INDUSTRY'];compact={k:v for k,v in latest.items() if k not in ('fund_details','index_weight_details')}
    compact['index_weight_details']=[]
    files['latest.json']=dump(OUT/'latest.json',compact)
    # Individual index histories retain the original groups and exact monetary values.
    histories={}
    for snap in radar['snapshots']:
        for g in snap['groups']:histories.setdefault(g['index_provider']+':'+g['index_code'],[]).append({'date':snap['as_of'],'group':g})
    for key,rows in histories.items():files['indices/'+key.replace(':','_')+'.json']=dump(OUT/'indices'/(key.replace(':','_')+'.json'),rows)
    # Industry trend lines only need one value and coverage per day, not every ETF edge.
    hist=modules['DISCLOSED_INDUSTRY_HISTORY']['snapshots'];trends={}
    for s in hist:
        for row in s['sector_rows']:trends.setdefault(row['label'],[]).append({'as_of':s['as_of'],'value':None if row['flow_cny'] is None else float(row['flow_cny'])/1e8,'count':row['etf_count']})
    files['industry-trends.json']=dump(OUT/'industry-trends.json',trends)
    dates=[{k:s[k] for k in ('as_of','baseline_date','dates','complete_groups')} for s in radar['snapshots']]
    trend=[{'day':s['as_of'],'n':len(s['rows']),'v':sum(r[1] for r in s['rows'])/1e8 if s['rows'] else None} for s in etf['snapshots'][-60:]]
    boot={'version':hashlib.sha256((ROOT/'backend/rolling-radar-5d.json').read_bytes()+(ROOT/'backend/latest-industry-estimate.json').read_bytes()).hexdigest()[:16],
        'latest':last,'dates':dates,'audit_summary':radar['audit_summary'],'dashboard_trend':trend,
        'sector_taxonomy':modules['SECTOR_CROSSBORDER']['sector_taxonomy'],
        'snapshots':snapshots,'modules':{n:'modules/'+n+'.json' for n in modules if n not in snapshots},
        'files':{k:{'bytes':v} for k,v in files.items()}}
    # File inventory is for build/audit; boot manifest deliberately stays small.
    inventory=boot.pop('files');dump(OUT/'manifest.json',boot);dump(OUT/'inventory.json',inventory)
    dump(ROOT/'backend/public-data-build.json',{'files':len(files),'total_bytes':sum(files.values()),'latest':last,'windows':len(dates),'lossless':True})
    print({'files':len(files),'windows':len(dates),'latest_bytes':files['latest.json'],'bytes':sum(files.values())})
if __name__=='__main__':main()
