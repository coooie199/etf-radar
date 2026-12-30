"""Collect one completed exchange day and rebuild all local views."""
import argparse
import json
import subprocess
import sys
from datetime import datetime,timedelta,timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parent
BEIJING=timezone(timedelta(hours=8))
def now():return datetime.now(BEIJING)

def run(status,script,*args):
    command=[sys.executable,str(ROOT/script),*args]
    started=now()
    print('RUN',script,*args,flush=True)
    result=subprocess.run(command,cwd=ROOT.parent,stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT,text=True,errors='replace')
    log_path=Path(status['log_path'])
    with log_path.open('a',encoding='utf8') as log:
        log.write(f'RUN {script} {list(args)}\n{result.stdout}\n')
    if result.stdout:print(result.stdout[-2000:],flush=True)
    status['steps'].append({'script':script,'args':list(args),'started_at_beijing':started.isoformat(),
                            'finished_at_beijing':now().isoformat(),'exit_code':result.returncode})
    if result.returncode:raise RuntimeError(f'{script} failed with exit code {result.returncode}')

def discover_day(status):
    start=now().date()-timedelta(days=1)
    errors=[]
    for offset in range(10):
        day=start-timedelta(days=offset)
        if day.weekday()>4:continue
        try:
            run(status,'collect_daily_shares.py','--date',day.isoformat())
            status['date_probe_failures']=errors
            return day.isoformat()
        except RuntimeError as error:errors.append({'date':day.isoformat(),'error':str(error)})
    status['date_probe_failures']=errors
    raise RuntimeError('No completed SSE and SZSE share day was available in the prior 10 calendar days')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',default='auto',help='YYYY-MM-DD, or auto for latest available exchange day')
    p.add_argument('--use-archived-raw',action='store_true',help='rebuild without refetching exchanges')
    p.add_argument('--backfill-from',help='recover every exchange session from YYYY-MM-DD through the selected date before rebuilding')
    p.add_argument('--full-refresh',action='store_true',help='run the slower research-wide source refresh instead of daily incremental mode')
    args=p.parse_args()
    if not args.use_archived_raw and not args.full_refresh:
        command=[sys.executable,str(ROOT/'daily_incremental_update.py'),'--date',args.date]
        if args.backfill_from:command+=['--backfill-from',args.backfill_from]
        subprocess.run(command,cwd=ROOT.parent,check=True);return
    status={'started_at_beijing':now().isoformat(),'requested_date':args.date,'steps':[],'result':'running'}
    status['run_kind']='archive_rebuild' if args.use_archived_raw else 'collection_update'
    log_dir=ROOT/'update-logs';log_dir.mkdir(exist_ok=True)
    status['log_path']=str(log_dir/f'update-{now().strftime("%Y%m%dT%H%M%S")}.log')
    try:
        if args.use_archived_raw:
            if args.date=='auto':raise ValueError('--use-archived-raw requires an explicit date')
            day=args.date
        elif args.date=='auto':day=discover_day(status)
        else:
            day=args.date
            run(status,'collect_daily_shares.py','--date',day)
        status['as_of']=day
        if args.backfill_from:
            if args.use_archived_raw:raise ValueError('Backfill requires collection mode')
            run(status,'collect_recent_history.py','--start',args.backfill_from,'--end',day)
        run(status,'refresh_universe_daily.py','--date',day)
        if not args.use_archived_raw:run(status,'merge_official_roster.py')
        run(status,'reconcile_cached_mappings.py')
        run(status,'collect_profiles.py')
        run(status,'audit_unmapped.py')
        if not args.use_archived_raw:
            run(status,'collect_cni_product_mappings.py')
            run(status,'collect_external_index_catalogues.py')
            run(status,'collect_remaining_mapping_evidence.py')
            run(status,'collect_historical_fund_reports.py','--all-domestic')
            run(status,'collect_sw_industry_prices.py','--end-date',day)
            run(status,'collect_trading_calendar.py')
            run(status,'supplement_sw_prices.py')
            run(status,'collect_archived_index_weights.py')
            run(status,'refresh_missing_nav.py')
            run(status,'collect_sw_pit_seed.py')
            run(status,'collect_sse_official_nav.py','--expected-nav-date',day)
            run(status,'collect_daily_nav_em.py','--date',day)
            run(status,'collect_daily_indices.py','--date',day)
        for script in ('normalize_history.py','audit_nav_pending.py','audit_share_nav_jumps.py','build_rolling_radar.py','build_etf_flows.py',
                       'build_sector_crossborder.py','verify_rolling_latest.py',
                       'report_nav_coverage.py','build_enhanced_benchmarks.py','build_mapping_ledger.py',
                       'build_hsi_relationships.py','build_nasdaq_relationships.py','build_additional_provider_mappings.py','build_ftse_product_mappings.py','build_csi_issuer_extensions.py','build_mapping_ledger.py',
                       'audit_full_coverage.py','build_sw_pit_intervals.py','build_sw_exposure.py','build_weighted_industry.py',
                       'build_stock_identity_evidence.py','build_report_period_industry.py','build_disclosed_industry_history.py','build_industry_drilldown.py','report_disclosed_industry_history.py','build_archive_weight_coverage.py','build_index_industry_history_view.py','build_sector_crossborder.py','build_attribution.py','build_mapping_ledger.py',
                       'report_sw_exposure.py','archive_industry_snapshots.py','audit_historical_industry.py','audit_remaining_groups.py',
                       'report_product_audit.py','report_source_integration.py','audit_mapping_queue.py','audit_seven_industries.py','audit_unresolved_and_daily_weights.py','build_mapping_ledger.py','report_mapping_progress.py','report_historical_weight_progress.py','report_source_access_cost.py','report_two_views.py'):
            run(status,script)
        radar=json.loads((ROOT/'rolling-radar-5d.json').read_text(encoding='utf8'))
        if radar['snapshots'][-1]['as_of']!=day:raise RuntimeError('published date differs from collected day')
        nav=json.loads((ROOT/'history-quality.json').read_text(encoding='utf8'))['counts']
        index=json.loads((ROOT/'daily-index-coverage.json').read_text(encoding='utf8'))
        daily_nav=json.loads((ROOT/'daily-nav-coverage.json').read_text(encoding='utf8'))
        if daily_nav['date']!=day or index['date']!=day:raise RuntimeError('daily coverage report date mismatch')
        latest_nav_missing=len(daily_nav['eastmoney_missing'])+len(daily_nav['errors'])
        index_missing=index.get('csi_missing_after',0)+index.get('cni_missing_after',0)
        pending_mapping=radar['audit_summary'].get('passive_stock_other_mapping_pending',0)
        incomplete_groups=len(radar['snapshots'][-1]['groups'])-radar['snapshots'][-1]['complete_groups']
        status.update(result='success' if not latest_nav_missing and not index_missing and not index['errors'] and not pending_mapping and not incomplete_groups else 'partial',
                      shares=nav['sse_shares']+nav['szse_shares'],
                      share_nav_matched=nav['matched_share_nav'],
                      latest_complete_index_groups=radar['snapshots'][-1]['complete_groups'],
                      latest_nav_missing=latest_nav_missing,index_request_errors=len(index['errors']),
                      index_missing_after=index_missing,
                      stock_mapping_pending=pending_mapping,incomplete_index_groups=incomplete_groups,
                      index_rate_limited_deferred=len(index.get('csi_deferred_rate_limit_codes',[])))
    except Exception as error:
        status.update(result='failed',error=str(error))
        raise
    finally:
        finished=now()
        status['finished_at_beijing']=finished.isoformat()
        status['finished_before_0730_beijing']=finished.time()<datetime.strptime('07:30','%H:%M').time()
        status['production_sla_met']=status['result']=='success' and status['finished_before_0730_beijing'] and not args.use_archived_raw
        payload=json.dumps(status,ensure_ascii=False,indent=2)
        (ROOT/'daily-update-status.json').write_text(payload,encoding='utf8')
        (ROOT.parent/'data'/'generated'/'daily-update-status.js').write_text('window.DAILY_UPDATE_STATUS='+payload+';',encoding='utf8')
        with (ROOT/'daily-update-history.jsonl').open('a',encoding='utf8') as history:
            history.write(json.dumps(status,ensure_ascii=False,separators=(',',':'))+'\n')
        subprocess.run([sys.executable,str(ROOT/'audit_update_sla.py')],cwd=ROOT.parent,check=False)

if __name__=='__main__':main()
