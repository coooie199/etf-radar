"""Official-first incremental refresh; failed candidates never replace public data.

Run in a clean checkout after hydrate_research.py. No model API is called.
"""
import argparse,json,sqlite3,subprocess,sys,time,os,hashlib
from concurrent.futures import ThreadPoolExecutor,as_completed
from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent;B=ROOT/'backend';TZ=timezone(timedelta(hours=8))
COLLECTION_WARNINGS=[]
def read(p):return json.loads(p.read_text(encoding='utf8'))
def dump(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,separators=(',',':')),encoding='utf8')
def run(name,*args,timeout=1200):
    print('RUN',name,*args,flush=True);subprocess.run([sys.executable,str(B/(name+'.py')),*args],cwd=ROOT,check=True,timeout=timeout)
def positive(v,zero=False):
    value=D(str(v).replace(',',''))
    if not value.is_finite() or value<0 or (value==0 and not zero):raise ValueError('Invalid number')
    return str(value)
def shares(db,day):
    try:run('collect_daily_shares','--date',day,timeout=180)
    except (subprocess.CalledProcessError,subprocess.TimeoutExpired,RuntimeError) as e:
        cached=dict(db.execute('SELECT code,exchange FROM shares WHERE date=?',(day,)))
        valid_day=read(ROOT/'data/public/manifest.json')['latest']
        # Reuse only the already published exact observation day. Never carry
        # yesterday's shares forward to manufacture a new trading day.
        if day!=valid_day or len(cached)<1000:raise
        COLLECTION_WARNINGS.append({'source':'official_shares','date':day,'status':'cached_exact_verified_day','reason':type(e).__name__,'rows':len(cached),'note':'仅复用同观察日已验证记录，不代表新交易日新增披露'})
        return cached
    rows=[(r['SEC_CODE'],day,str(D(positive(r['TOT_VOL'],True))*10000),'SSE',str(r['TOT_VOL']),'万份','×10000','https://query.sse.com.cn/commonQuery.do') for r in read(B/'industry-raw'/('sse-'+day+'.json'))['result']]
    rows.extend((r['code'],day,positive(r['shares'],True),'SZSE',str(r['shares']),'份','×1',r['source']) for r in read(B/'szse-shares.json') if r['date']==day)
    if len(rows)<1000 or len(rows)!=len({r[0] for r in rows}):raise ValueError('Share coverage/duplicate gate failed')
    for row in rows:db.execute('INSERT OR REPLACE INTO shares VALUES(?,?,?,?,?,?,?,?)',row)
    return {r[0]:r[3] for r in rows}
def nav(db,day,codes):
    import requests,re
    from collect_daily_nav_em import fetch
    folder=B/'supplements/daily-nav'/day;folder.mkdir(parents=True,exist_ok=True);errors=[];official=0
    try:
        response=requests.get('https://query.sse.com.cn/commonQuery.do',params={'isPagination':'false','sqlId':'COMMON_SSE_CP_JJLB_ETFJJGK_GGSGSHQD_JBXX_C'},headers={'Referer':'https://etf.sse.com.cn/'},timeout=25);response.raise_for_status()
        seen=set()
        for row in response.json().get('result',[]):
            c=row.get('TRADE_CODE')
            if codes.get(c)!='SSE' or row.get('PRE_TRADING_DAY')!=day.replace('-',''):continue
            if c in seen:raise ValueError('Duplicate PCF key')
            seen.add(c);v=positive(re.sub(r'[^0-9.]','',str(row.get('NAV',''))))
            db.execute('INSERT OR REPLACE INTO nav VALUES(?,?,?,?)',(c,day,v,'SSE_PCF_PRIOR_DAY_NAV|'+response.url));official+=1
    except requests.RequestException as e:errors.append({'stage':'SSE_NAV','reason':str(e)[:160]})
    # SZSE same-day formal NAV, not IOPV, is not consistently exposed by current
    # validated collectors. Missing exact-date NAV goes through EM, never a price.
    needed=set(codes)-{r[0] for r in db.execute('SELECT code FROM nav WHERE date=?',(day,))};deadline=time.monotonic()+480
    def one(c):return fetch(c,day,folder) if time.monotonic()<deadline else {'code':c,'status':'deferred_budget'}
    with ThreadPoolExecutor(3) as pool:
        jobs={pool.submit(one,c):c for c in sorted(needed)}
        for future in as_completed(jobs):
            try:
                row=future.result()
                if row['status']=='ok':db.execute('INSERT OR IGNORE INTO nav VALUES(?,?,?,?)',(row['code'],day,positive(row['row']['DWJZ']),'EM|'+row['source']))
                else:errors.append({'code':jobs[future],'reason':row['status']})
            except Exception as e:errors.append({'code':jobs[future],'reason':str(e)[:120]})
    return {'official_sse_rows':official,'fallback_requested':len(needed),'issues':errors,'szse_official_nav':'not_yet_validated; exact-date EM fallback'}
def indices(db,day):
    # Existing collectors retain provider/code/name and common-date cross checks.
    issues=[]
    for name,args in [('collect_daily_indices',['--date',day,'--missing-only','--tracked-only','--budget-seconds','120']),('alt-official-sse',['--day',day]),('alt-official-sse',['--szse','--day',day]),('alt-market-em',['--as-of',day])]:
        try:run(name,*args,timeout=600)
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired) as e:issues.append({'source':name,'reason':str(e)[:160]})
    for row in read(B/'all-index-catalog.json')['records']:
        for point in row['points']:
            d=point['tradeDate'];d=d[:4]+'-'+d[4:6]+'-'+d[6:]
            if d<=day:db.execute('INSERT OR REPLACE INTO idx VALUES(?,?,?,?)',(row['code'],d,positive(point['close']),row.get('daily_sources',{}).get(d,row['source'])))
    report=read(B/'index-close-supplements.json');selected={(r['code'],r['date']):r for r in report['records']}
    for kind,file in [('SSE','alt-official-candidates.json'),('SZSE','alt-official-szse-candidates.json'),('EM','alt-market-candidates.json')]:
        p=B/file
        if not p.exists():continue
        for row in read(p)['records']:
            proof=B/row['evidence_file']
            if hashlib.sha256(proof.read_bytes()).hexdigest()!=row['sha256']:raise ValueError('Index evidence hash changed')
            for point in row['points']:
                d=point['tradeDate'];d=d[:4]+'-'+d[4:6]+'-'+d[6:];key=(row['code'],d)
                if d>day:continue
                old=db.execute('SELECT source FROM idx WHERE code=? AND date=?',key).fetchone()
                if old:continue
                source='TX' if row.get('source_kind')=='tencent' else kind
                db.execute('INSERT INTO idx VALUES(?,?,?,?)',(*key,positive(point['close']),source+'|'+row['source']))
                selected[key]={'code':key[0],'date':d,'close':positive(point['close']),'kind':source,'source':row['source'],'sha256':row['sha256']}
    report['records']=list(selected.values());dump(B/'index-close-supplements.json',report)
    return issues
def sw_prices(day):
    import collect_sw_industry_prices as sw
    old=read(B/'sw-industry-price-history.json');by={r['code']:r for r in old['records']};errors=[]
    start=read(B/'rolling-radar-5d.json')['snapshots'][0]['dates'][0]
    with ThreadPoolExecutor(3) as pool:
        jobs={pool.submit(sw.one,p,start,day):p.stem for p in (B/'industry-exposure').glob('sw-*.json')}
        for future in as_completed(jobs):
            try:
                row=future.result();prior=by.get(row['code'],{});row['prices']={**prior.get('prices',{}),**row['prices']};by[row['code']]=row
            except Exception as e:errors.append({'code':jobs[future],'reason':str(e)[:160]})
    old.update(records=list(by.values()),errors=errors);dump(B/'sw-industry-price-history.json',old);return errors
def report(state):
    p=ROOT/'reports/AUTOMATED_UPDATE.md'
    p.write_text('# 自动更新运行记录\n\n```json\n'+json.dumps(state,ensure_ascii=False,indent=2)+'\n```\n\n申赎采用份额变化×同日单位净值；缺失不填零；新事件需人工证据确认；未达到连续十交易日07:30验收。\n',encoding='utf8')
def main():
    p=argparse.ArgumentParser();p.add_argument('--offline-check',action='store_true');p.add_argument('--date');args=p.parse_args()
    now=datetime.now(TZ);m=read(ROOT/'data/public/manifest.json');calendar=read(B/'trading-calendar-secondary.json')['dates'];yesterday=(now.date()-timedelta(days=1)).isoformat()
    if yesterday>max(calendar):raise ValueError('Trading calendar expired; require official calendar refresh')
    day=args.date or (m['latest'] if args.offline_check else max(d for d in calendar if d<=yesterday))
    if day not in calendar or day<m['latest']:raise ValueError('Invalid/regressive observation date')
    state={'as_of':day,'previous_valid_date':m['latest'],'started_at_beijing':now.isoformat(),'run_kind':'offline_rebuild' if args.offline_check else 'cloud_incremental','steps':[],'production_sla_met':False}
    try:
        if not args.offline_check:
            with sqlite3.connect(B/'history.sqlite') as db:
                codes=shares(db,day);state['nav']=nav(db,day,codes)
                state['collection_warnings']=list(COLLECTION_WARNINGS)
                state['nav_delayed_backfill']={}
                for past in [d for d in calendar if d<day][-2:]:
                    prior_codes=dict(db.execute('SELECT code,exchange FROM shares WHERE date=?',(past,)))
                    state['nav_delayed_backfill'][past]=nav(db,past,prior_codes)
                state['index_issues']=indices(db,day)
            if not COLLECTION_WARNINGS:run('refresh_universe_daily','--date',day)
            run('collect_profiles',timeout=240);run('audit_unmapped');run('build_mapping_ledger')
            # Newly seen codes are explicitly pending until reviewed; never name-guess.
            state['new_funds_pending_review']=read(B/'universe.json').get('daily_refresh',{})
            state['industry_price_issues']=sw_prices(day)
            try:
                run('collect_announcement_delta','--through',now.date().isoformat(),'--budget-seconds','180',timeout=240)
                delta=read(B/'announcement-delta.json')
                state['announcement_check']={k:delta[k] for k in ('requested_codes','checked_codes','result')}
                state['announcement_candidates']=len(delta['critical_candidates'])
                # Important new source evidence remains pending human approval.
                # Do not automatically replace reviewed split/index/lifecycle inputs.
                dump(B/'cloud-announcement-candidates.json',{'records':delta['critical_candidates'],'status':'needs_human_confirmation'})
                monitor=read(B/'event-monitor.json');known={(e['etf_code'],e.get('source')) for e in monitor['events']}
                from check_critical_announcements import classify
                roster={r['code']:r['name'] for r in read(B/'universe.json')['universe']}
                for item in delta['critical_candidates']:
                    doc=item['document'];source='https://pdf.dfcfw.com/pdf/H2_'+doc['ID']+'_1.pdf'
                    if (item['etf_code'],source) in known:continue
                    monitor['events'].append({'etf_code':item['etf_code'],'etf_name':roster.get(item['etf_code'],''),'kind':classify(doc['TITLE']),'verification':'needs_review','effective_date':'','publication_date':doc['PUBLISHDATE'][:10],'effective_on_observation':False,'title':doc['TITLE'],'reason':'新增公告目录候选；须人工确认事件字段及生效日期，尚未改变计算输入。','source':source,'lifecycle_on_observation':'not_changed_by_candidate'})
                monitor.update(as_of=day,checked_at_utc=datetime.now(timezone.utc).isoformat(),scan_start=delta['start'],scan_end=delta['end'],requested_codes=delta['requested_codes'],checked_codes=delta['checked_codes'],feed_errors=len(delta['errors']))
                monitor['pending_records']=sum(e['verification']!='confirmed' for e in monitor['events']);dump(B/'event-monitor.json',monitor)
            except Exception as e:state['announcement_check']={'result':'failed','reason':str(e)[:160]}
        for name in ('audit_nav_pending','audit_share_nav_jumps','build_rolling_radar','build_etf_flows','build_sector_crossborder','build_latest_industry','test_latest_industry','build_attribution','verify_rolling_latest','build_disclosed_industry_history','build_industry_drilldown'):
            run(name);state['steps'].append(name)
        data=read(B/'latest-industry-estimate.json')
        if data['as_of']!=day or not data['included_etf_count']:raise ValueError('Latest calculation empty or wrong date')
        previous=read(ROOT/'data/public/latest.json')
        if data['included_etf_count']<max(100,int(previous['included_etf_count']*.8)):raise ValueError('Coverage dropped more than 20%; withhold candidate')
        # The full-report alternative remains distinct; rebuild it with original rules.
        env=dict(os.environ,ETF_HISTORY_FULL_REPORT='1')
        subprocess.run([sys.executable,str(B/'build_disclosed_industry_history.py')],cwd=ROOT,env=env,check=True,timeout=1500)
        state.update(result='partial',finished_at_beijing=datetime.now(TZ).isoformat(),note='有效输入已重算；缺失单列。现有已审核映射与事件保留，新公告和新基金待人工复核。')
        dump(B/'daily-update-status.json',state)
        supplements=read(B/'index-close-supplements.json');used={}
        for row in supplements['records']:
            if row['date'] in data['dates']:used.setdefault(row['code'],{})[row['date']]=row.get('kind','supplement')
        dump(B/'market-completion.json',{'day':day,'used':used,'source':'validated index-close-supplements.json; no price substitutions'})
        subprocess.run([sys.executable,'-m','agent.daily'],cwd=ROOT,check=True,timeout=120)
        brief=read(B/'agent-attribution-facts.json');brief={k:v for k,v in brief.items() if k not in ('funds','sectors')}
        facts=read(B/'agent-attribution-facts.json');brief['sectors']=[{k:v for k,v in s.items() if k!='members'} for s in facts['sectors']]
        dump(B/'public-module-AGENT_ATTRIBUTION.json',brief)
        # Public modules preserve historic data and are only replaced after checks.
        run('build_public_data');run_test=ROOT/'tests/test_public_data.py';subprocess.run([sys.executable,str(run_test)],cwd=ROOT,check=True)
        report(state)
    except Exception as e:
        state.update(result='failed',finished_at_beijing=datetime.now(TZ).isoformat(),failure_reason=type(e).__name__+': '+str(e)[:500]);report(state)
        dump(ROOT/'update-failure.json',state)
        print(json.dumps(state,ensure_ascii=False),flush=True);raise
    dump(ROOT/'update-run.json',state);print(json.dumps(state,ensure_ascii=False),flush=True)
if __name__=='__main__':main()
