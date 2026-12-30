"""Daily overlapping announcement scan; preserve raw pages and old catalogues."""
import argparse,hashlib,json,time
from concurrent.futures import ThreadPoolExecutor,as_completed
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
from threading import Event
from urllib.error import HTTPError
from urllib.parse import urlencode
from exchange_probe import read
ROOT=Path(__file__).resolve().parent
CRITICAL=('折算','拆分','合并份额','终止上市','终止交易','清算','变更标的指数','变更跟踪指数','更换标的指数','调整标的指数','指数更名','指数编制方案','变更基金名称','暂停申购','暂停赎回','恢复申购','恢复赎回')
STOP=Event()
DEADLINE=float('inf')
def read_json(path):return json.loads(path.read_text(encoding='utf8'))
def seed(code):
    for folder in ('historical-holdings/announcement-lists','announcement-evidence/mapping-all-lists','announcement-evidence/unmapped-all-lists'):
        path=ROOT/folder/(code+'.json')
        if path.exists():return read_json(path).get('records',[])
    return []
def scan(code,start,end,folder,previous):
    cached=previous.get(code,{})
    if cached.get('end') and cached['end']<start:
        start=min(start,(date.fromisoformat(cached['end'])-timedelta(days=3)).isoformat())
    if cached.get('checked_on')==date.today().isoformat() and cached.get('start','9999')<=start and cached.get('end','')>=end:
        return {**cached,'new_or_changed_ids':[],'reused_daily_scan':True}
    records=[];pages=[];complete=False
    for page in range(1,31):
        if time.monotonic()>DEADLINE:raise RuntimeError('deferred_after_time_budget')
        if STOP.is_set():raise RuntimeError('deferred_after_HTTP429')
        url='https://api.fund.eastmoney.com/f10/JJGG?'+urlencode({'fundcode':code,'pageIndex':page,'pageSize':100,'type':0})
        try:raw=read(url,f'https://fundf10.eastmoney.com/jjgg_{code}_0.html')
        except HTTPError as error:
            if error.code==429:STOP.set()
            raise
        payload=json.loads(raw);batch=payload.get('Data')
        if payload.get('ErrCode')!=0 or not isinstance(batch,list):raise ValueError('Invalid announcement response')
        if any(not r.get('ID') or not r.get('PUBLISHDATE') for r in batch):raise ValueError('Announcement identity/date missing')
        dates=[r['PUBLISHDATE'][:10] for r in batch]
        if dates!=sorted(dates,reverse=True):raise ValueError('Feed is not in date order; do not advance watermark')
        path=folder/f'{code}-p{page}.json';path.write_text(raw,encoding='utf8')
        pages.append({'url':url,'file':str(path.relative_to(ROOT)),'sha256':hashlib.sha256(raw.encode()).hexdigest()})
        records.extend(r for r in batch if start<=r['PUBLISHDATE'][:10]<=end)
        if not batch or min(dates)<start or page*100>=payload.get('TotalCount',0):complete=True;break
        time.sleep(.15)
    if not complete:raise ValueError('Date scan exceeded page limit; watermark retained')
    # Keep full old report history while refreshing recent publications.
    old=seed(code);by_id={r['ID']:r for r in old}
    changed=[r for r in records if by_id.get(r['ID'])!=r]
    if changed:
        target=ROOT/'historical-holdings/announcement-lists'/f'{code}.json';target.parent.mkdir(exist_ok=True,parents=True)
        if target.exists():(folder/f'{code}-prior-catalogue.json').write_bytes(target.read_bytes())
        by_id.update({r['ID']:r for r in records})
        merged=sorted(by_id.values(),key=lambda r:(r['PUBLISHDATE'],r['ID']),reverse=True)
        target.write_text(json.dumps({'code':code,'retrieved_at_utc':datetime.now(timezone.utc).isoformat(),
            'records':merged,'recent_pages':pages,'catalogue_kind':'archived_union_plus_complete_recent_date_scan_not_full_current_listing'},ensure_ascii=False,indent=2),encoding='utf8')
    return {'code':code,'start':start,'end':end,'checked_on':date.today().isoformat(),'records':records,'pages':pages,
            'new_or_changed_ids':[r['ID'] for r in changed],'complete_date_scan':True}
def main():
    p=argparse.ArgumentParser();p.add_argument('--since');p.add_argument('--through',default=date.today().isoformat());p.add_argument('--limit',type=int);p.add_argument('--budget-seconds',type=float,default=0)
    args=p.parse_args();end=args.through
    global DEADLINE
    DEADLINE=time.monotonic()+args.budget_seconds if args.budget_seconds else float('inf')
    start=args.since or (date.fromisoformat(end)-timedelta(days=14)).isoformat()
    if start>end:raise ValueError('Date range reversed')
    roster=read_json(ROOT/'universe.json')['universe'];codes=sorted({r['code'] for r in roster})
    if args.limit:codes=codes[:args.limit]
    state_path=ROOT/'announcement-delta-state.json';prior=read_json(state_path).get('codes',{}) if state_path.exists() else {}
    folder=ROOT/'announcement-evidence/daily-delta'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ');folder.mkdir(parents=True)
    checked={};errors=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs={pool.submit(scan,c,start,end,folder,prior):c for c in codes}
        for n,job in enumerate(as_completed(jobs),1):
            try:checked[jobs[job]]=job.result()
            except Exception as error:errors.append({'code':jobs[job],'error':str(error)[:220]})
            if n%100==0:print({'announcement_codes_checked':n,'total':len(codes),'errors':len(errors)},flush=True)
    merged={**prior,**checked};state_path.write_text(json.dumps({'codes':merged},ensure_ascii=False),encoding='utf8')
    selected={}
    for code,data in checked.items():
        for row in data['records']:
            if any(term in row['TITLE'] for term in CRITICAL):
                key=(code,row['ID']);selected[key]={'etf_code':code,'document':row}
    out={'start':start,'end':end,'requested_codes':len(codes),'checked_codes':len(checked),'errors':errors,
        'critical_candidates':list(selected.values()),'new_or_changed_records':sum(len(r['new_or_changed_ids']) for r in checked.values()),
        'source':'https://api.fund.eastmoney.com/f10/JJGG','checked_at_utc':datetime.now(timezone.utc).isoformat(),
        'watermark_policy':'overlapping 14-calendar-day rescan; failed codes retain last success; no absence-of-event inference for failed feeds',
        'result':'partial' if errors else 'success'}
    (ROOT/'announcement-delta.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    print({k:v for k,v in out.items() if k!='critical_candidates'})
if __name__=='__main__':main()
