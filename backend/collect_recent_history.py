"""Recover each real trading date, independently recording collection failures.

No synthetic calendar skipping, stale NAV substitution, or holdings backfill.
Run normalization and view builders only after this sequential writer finishes.
"""
import argparse,json,subprocess,sys
from datetime import datetime,timedelta,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def main():
    p=argparse.ArgumentParser();p.add_argument('--start',required=True)
    p.add_argument('--end',default=(datetime.now(timezone(timedelta(hours=8))).date()-timedelta(days=1)).isoformat())
    args=p.parse_args()
    calendar=json.loads((ROOT/'trading-calendar-secondary.json').read_text(encoding='utf8'))['dates']
    if args.start>args.end or args.end>max(calendar):raise ValueError('Invalid date range or calendar not refreshed')
    days=[d for d in calendar if args.start<=d<=args.end]
    status={'start':args.start,'end':args.end,'dates':days,'steps':[],
            'started_at_utc':datetime.now(timezone.utc).isoformat(),'result':'running'}
    out=ROOT/'update-logs';out.mkdir(exist_ok=True)
    status_path=ROOT/'recent-history-update.json'
    def run(script,*arguments):
        print('RUN',script,*arguments,flush=True)
        result=subprocess.run([sys.executable,str(ROOT/script),*arguments],cwd=ROOT.parent,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace')
        log=out/f'recovery-{script.removesuffix(".py")}-{arguments[-1] if arguments else "all"}.log'
        log.write_text(result.stdout,encoding='utf8')
        status['steps'].append({'script':script,'args':list(arguments),'exit_code':result.returncode,'log':str(log.relative_to(ROOT))})
        status_path.write_text(json.dumps(status,ensure_ascii=False,indent=2),encoding='utf8')
        print(result.stdout[-1200:],flush=True)
        return result.returncode==0
    # Complete shares and NAV first; price limits must not delay cash recovery.
    for day in days:
        if not run('collect_daily_shares.py','--date',day):
            if not run('collect_daily_shares.py','--date',day):continue
            status['steps'][-2]['recovered']=True
        if day==days[-1]:run('collect_sse_official_nav.py','--missing-only','--expected-nav-date',day)
        run('collect_daily_nav_em.py','--missing-only','--date',day)
    run('collect_sw_industry_prices.py','--end-date',args.end)
    run('supplement_sw_prices.py')
    for day in days:run('collect_daily_indices.py','--missing-only','--tracked-only','--date',day)
    run('alt-official-sse.py','--day',args.end)
    run('alt-official-sse.py','--szse','--day',args.end)
    run('alt-market-em.py','--as-of',args.end)
    status['result']='finished_with_errors' if any(s['exit_code'] and not s.get('recovered') for s in status['steps']) else 'finished'
    status['finished_at_utc']=datetime.now(timezone.utc).isoformat()
    status_path.write_text(json.dumps(status,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(status,ensure_ascii=False),flush=True)

if __name__=='__main__':main()
