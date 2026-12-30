"""Archive dated issuer holdings reports; never substitute present holdings."""
import argparse,json,re
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from collect_mapping_announcements import one as listing
from collect_split_documents import one as download
ROOT=Path(__file__).resolve().parent

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--max-etfs',type=int,default=250);parser.add_argument('--all-domestic',action='store_true');args=parser.parse_args()
    targets=['510300','510500','512100','588000','159915','512580','159766','159996']
    # Broaden collection toward each sector's largest observed index exposure.
    # Current composition selects retrieval candidates only; it is never a
    # substitute for any historical report's actual holdings or industry data.
    exposure=json.loads((ROOT/'sw-industry-exposure.json').read_text(encoding='utf8'))['records']
    ledger=json.loads((ROOT/'etf-index-sector-ledger.json').read_text(encoding='utf8'))['records']
    universe={r['code']:r for r in json.loads((ROOT/'universe.json').read_text(encoding='utf8'))['universe']}
    sectors={s for r in exposure for s in r['sector_weights_pct']}
    for sector in sectors:
        best=max(exposure,key=lambda r:r['sector_weights_pct'].get(sector,0))
        funds=[r for r in ledger if r['index_code']==best['index_code'] and (r.get('index_identity') or {}).get('provider')==best['provider'] and r['relation_type']!='enhanced_benchmark']
        if funds:
            chosen=min(funds,key=lambda r:(universe.get(r['etf_code'],{}).get('official_listing_date') or '9999',r['etf_code']))
            targets.append(chosen['etf_code'])
    # Broaden actual-report coverage, not a present-weight backfill. Rank by
    # largest observed historical baseline AUM, then confirm every report date.
    history=json.loads((ROOT/'rolling-etf-flows.json').read_text(encoding='utf8'))
    eligible={r['etf_code'] for r in ledger if r.get('asset_bucket')=='domestic_equity'}
    regions={r['code']:r.get('index_metadata',{}).get('regionEn') for r in json.loads((ROOT/'official-mappings.json').read_text(encoding='utf8'))['records']}
    known_non_mainland={code for code in eligible if regions.get(code) not in (None,'China Mainland')}
    eligible-=known_non_mainland
    maximum={}
    for snapshot in history['snapshots']:
        for row in snapshot['rows']:
            if row[0] in eligible and row[2] is not None:maximum[row[0]]=max(maximum.get(row[0],0),row[2])
    selected=set(targets)
    prior=ROOT/'historical-holdings/report-plan.json'
    if prior.exists():selected.update(json.loads(prior.read_text(encoding='utf8')).get('target_codes',[]))
    if args.all_domestic:selected.update(eligible)
    for code in sorted(maximum,key=lambda c:(-maximum[c],c)):
        if len(selected)>=args.max_etfs:break
        selected.add(code)
    targets=sorted(selected)
    plan=[];errors=[];out=ROOT/'historical-holdings';out.mkdir(exist_ok=True)
    radar=json.loads((ROOT/'rolling-radar-5d.json').read_text(encoding='utf8'))['snapshots']
    first,last=radar[0]['as_of'],radar[-1]['as_of']
    # Earlier disclosed reports seed a separate, explicitly lagged historical
    # proxy. They never replace the strict daily weights or period-end points.
    seed_start=str(int(first[:4])-(int(first[5:7])<=6))+'-06-30'
    lists=out/'announcement-lists';lists.mkdir(exist_ok=True)
    for target_position,code in enumerate(targets,1):
        fresh=lists/(code+'.json')
        rows=json.loads(fresh.read_text(encoding='utf8'))['records'] if fresh.exists() else []
        for folder in ('mapping-all-lists','unmapped-all-lists'):
            if rows:break
            p=ROOT/'announcement-evidence'/folder/(code+'.json')
            if p.exists():rows=json.loads(p.read_text(encoding='utf8'))['records'];break
        if not rows:
            try:rows=listing(code,0,lists)['records']
            except Exception as e:errors.append({'code':code,'error':str(e)});continue
        selected={}
        for r in rows:
            title=r['TITLE'];period=None;kind=None
            digits=str.maketrans('〇零一二三四五六七八九','00123456789')
            title=re.sub(r'[〇零一二三四五六七八九0-9]{4}(?=年)',lambda m:m[0].translate(digits),title)
            match=re.search(r'(\d{4})\s*年(?:年度|度)?报告',title)
            semi=re.search(r'(\d{4})\s*年度?(?:中期|半年度?)报告',title)
            quarter=re.search(r'(\d{4})\s*年度?第?([一二三四1234])季度报告',title)
            if match:period=match[1]+'-12-31';kind='full_annual'
            elif semi:period=semi[1]+'-06-30';kind='full_semiannual'
            elif quarter:
                q={'一':1,'二':2,'三':3,'四':4,'1':1,'2':2,'3':3,'4':4}[quarter[2]]
                period=quarter[1]+['-03-31','-06-30','-09-30','-12-31'][q-1];kind='quarterly_top10'
            if not period or not seed_start<=period<=last or any(t in title for t in ('提示性','摘要','旗下部分','更正')):continue
            if period in selected and selected[period]['coverage_kind'].startswith('full_') and kind=='quarterly_top10':continue
            if period in selected and selected[period]['coverage_kind']=='quarterly_top10' and kind.startswith('full_'):
                selected.pop(period)
            if period not in selected or r['PUBLISHDATE']>selected[period]['document']['PUBLISHDATE']:
                selected[period]={'etf_code':code,'economic_date':period,'coverage_kind':kind,'document':r}
        plan.extend(selected.values())
        if not selected:errors.append({'code':code,'error':'no_target_period_reports_in_cached_announcement_list'})
        if target_position%100==0:print({'catalogues_processed':target_position,'target_codes':len(targets),'reports_planned':len(plan),'errors':len(errors)},flush=True)
    (out/'collection-queue.json').write_text(json.dumps({'target_codes':targets,'records':plan,'errors':errors,
        'known_non_mainland_excluded_from_new_targets':sorted(known_non_mainland),'mode':'all_domestic_candidates' if args.all_domestic else 'bounded_candidates',
        'note':'Prior targets/evidence retained; market classification is a retrieval filter, not a historical effective-date claim.'},ensure_ascii=False,indent=2),encoding='utf8')
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs={pool.submit(download,r['document']):r for r in plan}
        for n,future in enumerate(as_completed(jobs),1):
            try:future.result()
            except Exception as e:errors.append({'code':jobs[future]['etf_code'],'id':jobs[future]['document']['ID'],'error':str(e)})
            if n%100==0:print({'reports_processed':n,'planned':len(plan),'errors':len(errors)},flush=True)
    (out/'report-plan.json').write_text(json.dumps({'target_codes':targets,'sampling_basis':'retrieval_candidates_from_current_universe_not_historical_pit_universe','records':plan,'errors':errors},ensure_ascii=False,indent=2),encoding='utf8')
    print({'planned_reports':len(plan),'errors':len(errors)})

if __name__=='__main__':main()
