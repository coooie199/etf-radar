"""Daily collection, dated-event checks and audited local rebuild; no deployment."""
import argparse,json,os,subprocess,sys
from datetime import datetime,timedelta,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parent
TZ=timezone(timedelta(hours=8))
def run_update():
    p=argparse.ArgumentParser();p.add_argument('--date',default='auto');p.add_argument('--backfill-from');p.add_argument('--lookback',type=int,default=5)
    p.add_argument('--use-collected-market',action='store_true',help='reuse market files, still scan current announcements; never counts as production SLA')
    args=p.parse_args();started=datetime.now(TZ)
    state={'run_kind':'incremental_archive_rebuild' if args.use_collected_market else 'daily_incremental_collection','started_at_beijing':started.isoformat(),'steps':[],'result':'running'}
    logs=ROOT/'update-logs';logs.mkdir(exist_ok=True)
    log=logs/('incremental-'+started.strftime('%Y%m%dT%H%M%S')+'.log')
    def run(script,*arguments):
        print('RUN',script,*arguments,flush=True)
        result=subprocess.run([sys.executable,str(ROOT/script),*arguments],cwd=ROOT.parent,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0) if os.name=='nt' else 0)
        with log.open('a',encoding='utf8') as f:f.write(script+' '+str(arguments)+'\n'+result.stdout+'\n')
        print(result.stdout[-1500:],flush=True);state['steps'].append({'script':script,'exit_code':result.returncode})
        if result.returncode:raise RuntimeError(script+' failed')
    try:
        run('collect_trading_calendar.py')
        calendar=json.loads((ROOT/'trading-calendar-secondary.json').read_text(encoding='utf8'))['dates']
        yesterday=(started.date()-timedelta(days=1)).isoformat()
        state['expected_previous_trading_day']=max(d for d in calendar if d<=yesterday)
        day=max(d for d in calendar if d<=yesterday) if args.date=='auto' else args.date
        today=started.date().isoformat()
        if args.date=='auto' and not args.use_collected_market and today in calendar and started.hour>=18:
            try:
                run('collect_daily_shares.py','--date',today)
            except RuntimeError:
                state['evening_probe']='same_day_shares_unavailable_or_request_failed'
            else:
                day=today
                state['evening_probe']='both_exchanges_available'
        if day not in calendar or (day>yesterday and state.get('evening_probe')!='both_exchanges_available'):raise ValueError('Use a completed real trading date')
        state['as_of']=day;eligible=[d for d in calendar if d<=day]
        start=args.backfill_from or eligible[-max(1,args.lookback)]
        if not args.use_collected_market:
            run('collect_recent_history.py','--start',start,'--end',day)
            recent=json.loads((ROOT/'recent-history-update.json').read_text(encoding='utf8'))
            state['collection_errors']=[s for s in recent['steps'] if s['exit_code'] and not s.get('recovered')]
        run('collect_announcement_delta.py');run('collect_index_announcements.py');run('check_critical_announcements.py');run('test_event_rules.py')
        run('refresh_universe_daily.py','--date',day);run('collect_profiles.py');run('audit_unmapped.py')
        for script in ('normalize_history.py','audit_nav_pending.py','audit_share_nav_jumps.py','build_rolling_radar.py',
                       'build_etf_flows.py','build_sector_crossborder.py','build_mapping_ledger.py','build_weighted_industry.py',
                       'verify_rolling_latest.py','report_nav_coverage.py','audit_full_coverage.py'):
            run(script)
        for script in ('build_verified_mapping_extensions.py','build_mapping_ledger.py','collect_latest_weights.py',
                       'build_latest_industry.py','test_latest_industry.py','build_attribution.py',
                       'build_disclosed_industry_history.py','build_industry_drilldown.py','estimate_sw_previous_close.py','report_latest_strategy.py'):
            run(script)
        run('report_event_monitor.py');run('audit_nav_pending.py')
        result=subprocess.run([sys.executable,'-m','agent.daily'],cwd=ROOT.parent,capture_output=True,text=True)
        state['steps'].append({'script':'agent.daily','exit_code':result.returncode})
        if result.returncode:raise RuntimeError('每日事实草稿生成失败')
        radar=json.loads((ROOT/'rolling-radar-5d.json').read_text(encoding='utf8'));delta=json.loads((ROOT/'announcement-delta.json').read_text(encoding='utf8'))
        events=json.loads((ROOT/'critical-event-registry.json').read_text(encoding='utf8'))
        latest=radar['snapshots'][-1]
        if latest['as_of']!=day:raise RuntimeError('Calculated date differs from target')
        pending=sum(e['status']!='confirmed' for e in events['events'])
        structural_pending=sum(e['status']!='confirmed' and e['kind']!='subscription_status' for e in events['events'])
        ledger=json.loads((ROOT/'etf-index-sector-ledger.json').read_text(encoding='utf8'))
        mapping_pending=sum(r['verification_status'] in ('pending','unmatched') and r['asset_bucket'] in ('domestic_equity','crossborder_equity') for r in ledger['records'])
        nav_quality=json.loads((ROOT/'nav-pending-audit.json').read_text(encoding='utf8'))
        nav_pending=sum(r['status'] not in ('delisted','liquidating') for r in nav_quality['records'])
        state.update(result='partial' if delta['errors'] or structural_pending or mapping_pending or nav_pending or latest['complete_groups']<len(latest['groups']) else 'success',
            latest_complete_index_groups=latest['complete_groups'],critical_events_pending=pending,announcement_codes_checked=delta['checked_codes'],log_path=str(log))
        state['structural_event_candidates_pending']=structural_pending
        state.update(stock_mapping_pending=mapping_pending,active_same_date_nav_pending=nav_pending)
        if state.get('collection_errors'):state['result']='partial'
    except Exception as error:state.update(result='failed',error=str(error));raise
    finally:
        finished=datetime.now(TZ);state['finished_at_beijing']=finished.isoformat()
        state['finished_before_0730_beijing']=finished.hour<7 or finished.hour==7 and finished.minute<30
        state['production_sla_met']=state['result']=='success' and state['finished_before_0730_beijing'] and not args.use_collected_market and state.get('as_of')==state.get('expected_previous_trading_day')
        payload=json.dumps(state,ensure_ascii=False,indent=2)
        (ROOT/'daily-update-status.json').write_text(payload,encoding='utf8')
        (ROOT.parent/'data/generated/daily-update-status.js').write_text('window.DAILY_UPDATE_STATUS='+payload+';',encoding='utf8')
        with (ROOT/'daily-update-history.jsonl').open('a',encoding='utf8') as f:f.write(json.dumps(state,ensure_ascii=False)+'\n')
        subprocess.run([sys.executable,str(ROOT/'audit_update_sla.py')],cwd=ROOT.parent,check=False)
def main():
    from update_lock import daily_writer_lock
    with daily_writer_lock():run_update()
if __name__=='__main__':main()
