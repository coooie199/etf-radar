"""Latest five-session cash flows allocated with latest dated index weights.

One current estimate only. Never writes weights into historical industry days.
"""
import csv,json,sqlite3
from collections import defaultdict,Counter
from datetime import date
from decimal import Decimal as D
from pathlib import Path
from build_sector_crossborder import SW31_LABELS
from build_stock_identity_evidence import identity_name
from event_rules import split_factors,pending_split_dates,window_mapping_changed
from fund_status import inactive_dates
ROOT=Path(__file__).resolve().parent
def main():
    read=lambda n:json.loads((ROOT/n).read_text(encoding='utf8'))
    snap=read('rolling-radar-5d.json')['snapshots'][-1];days=snap['dates'];day=snap['as_of']
    ledger=read('etf-index-sector-ledger.json')['records'];weights={(r['provider'],r['index_code']):r for r in read('latest-index-weights.json')['records']}
    regions={r['code']:r.get('index_metadata',{}).get('regionEn') for r in read('official-mappings.json')['records']}
    profiles={p.stem:json.loads(p.read_text(encoding='utf8')) for p in (ROOT/'profiles').glob('*.json')}
    def mainland(r):
        if r['asset_bucket']!='domestic_equity':return False
        if regions.get(r['etf_code']) not in (None,'China Mainland'):return False
        target=profiles.get(r['etf_code'],{}).get('tracking_name') or r.get('index_name') or ''
        if any(w in target for w in ('港股','香港','港元','恒生','纳斯达克','日经','日本','标普500','标普美国')):return False
        return True
    candidates=[r for r in ledger if mainland(r)];inactive=inactive_dates();factors=split_factors();blocked=pending_split_dates()
    for e in read('corporate-actions.json')['records']:
        if e.get('event_type')=='share_conversion' and (e['code'],e['effective_date']) not in factors:blocked.add((e['code'],e['effective_date']))
    blocked.update((e['code'],e['effective_date']) for e in read('share-nav-jump-candidates.json')['candidates'])
    db=sqlite3.connect(ROOT/'history.sqlite');shares=defaultdict(dict);nav=defaultdict(dict)
    for code,d,v in db.execute('select code,date,shares from shares where date between ? and ?',(days[0],day)):shares[code][d]=D(v)
    for code,d,v in db.execute('select code,date,nav from nav where date between ? and ?',(days[0],day)):nav[code][d]=D(v)
    db.close();stocks=read('industry-exposure/stock-sw31.json')['stocks'];aliases=read('stock-identity-evidence.json')['stocks'];pit=defaultdict(list)
    for r in read('sw-industry-pit-intervals.json')['records']:pit[r['stock_code']].append(r)
    prices={r['sector']:r for r in read('sw-industry-price-history.json')['records']}
    sectors={s:{'flow':D(0),'base':D(0),'end':D(0),'codes':set(),'indices':set()} for s in SW31_LABELS}
    unknown={k:{'flow_cny':D(0),'baseline_aum_cny':D(0)} for k in ('mapping_unverified_or_nonpassive','weight_unavailable','stock_industry_unknown','rounding')}
    cache={};funds=[];edges=[];missing=[];weight_details={};total=base_total=end_total=weighted_base=D(0)
    def allocation(row):
        key=(row['provider'],row['index_code'])
        if key in cache:return cache[key]
        result=defaultdict(lambda:D(0));unassigned=D(0)
        for part in row['components']:
            code=part['component_code'];name=identity_name(part['component_name']);w=D(part['weight'])/100
            known=code in stocks and identity_name(stocks[code]['stock_name'])==name or name in aliases.get(code,{})
            matches=[p for p in pit[code] if p['sector'] and p['in_date']<=day and (not p['out_date'] or day<p['out_date'])]
            if known and len(matches)==1:result[matches[0]['sector']]+=w
            else:unassigned+=w
        cache[key]=(dict(result),unassigned,D(1)-sum(result.values(),D(0))-unassigned);return cache[key]
    for fund in candidates:
        code=fund['etf_code']
        if day>=inactive.get(code,'9999-12-31'):missing.append({'etf_code':code,'reason':'inactive_delisted_or_liquidating'});continue
        if any(d not in shares[code] or d not in nav[code] for d in days):missing.append({'etf_code':code,'reason':'missing_baseline_or_same_date_shares_NAV'});continue
        if any((code,d) in blocked for d in days[1:]):missing.append({'etf_code':code,'reason':'unverified_share_conversion'});continue
        base=shares[code][days[0]]*nav[code][days[0]];end=shares[code][day]*nav[code][day]
        if base<=0:missing.append({'etf_code':code,'reason':'nonpositive_baseline'});continue
        amount=sum(((shares[code][d]-shares[code][p]*factors.get((code,d),D(1)))*nav[code][d] for p,d in zip(days,days[1:])),D(0))
        total+=amount;base_total+=base;end_total+=end
        identity=fund.get('index_identity') or {};key=(identity.get('provider'),fund.get('index_code'));row=weights.get(key)
        status='mapping_unverified_or_nonpassive' if fund['verification_status']!='verified' or fund['relation_type']=='enhanced_benchmark' or window_mapping_changed(code,days[0],day) else 'weight_unavailable' if row is None else 'weighted'
        funds.append({'etf_code':code,'name':fund['name'],'flow_cny':str(amount),'baseline_aum_cny':str(base),'end_aum_cny':str(end),'index_identity':':'.join(key) if all(key) else None,'status':status})
        if status!='weighted':
            unknown[status]['flow_cny']+=amount;unknown[status]['baseline_aum_cny']+=base;continue
        if row['economic_date']>day:raise ValueError('Future economic weights forbidden')
        sector_weights,unassigned,rounding=allocation(row);weighted_base+=base;values=[]
        for label,w in sector_weights.items():
            if w<=0:continue
            v=sectors[label];v['flow']+=amount*w;v['base']+=base*w;v['end']+=end*w;v['codes'].add(code);v['indices'].add(key)
            values.append([list(SW31_LABELS).index(label),str(amount*w),str(base*w)])
        edges.append([code,values])
        for label,w in [('stock_industry_unknown',unassigned),('rounding',rounding)]:unknown[label]['flow_cny']+=amount*w;unknown[label]['baseline_aum_cny']+=base*w
        if key not in weight_details:weight_details[key]={'provider':key[0],'index_code':key[1],'index_name':fund['index_name'],'weight_date':row['economic_date'],'weight_age_days':(date.fromisoformat(day)-date.fromisoformat(row['economic_date'])).days,'source_kind':row['source_kind'],'source':row['source'],'evidence_file':row.get('evidence_file'),'sector_weights_pct':{s:str(w*100) for s,w in sector_weights.items()},'unknown_weight_pct':str(unassigned*100),'etf_codes':[]}
        weight_details[key]['etf_codes'].append(code)
    rows=[]
    for label,v in sectors.items():
        price=prices.get(label,{});series=price.get('prices',{});ret=(D(series[day])/D(series[days[0]])-1)*100 if day in series and days[0] in series else None
        rows.append({'label':label,'flow_cny':str(v['flow']) if v['codes'] else None,'baseline_aum_cny':str(v['base']) if v['codes'] else None,'end_aum_cny':str(v['end']) if v['codes'] else None,'flow_ratio_pct':str(v['flow']/v['base']*100) if v['base']>0 else None,'etf_count':len(v['codes']),'index_count':len(v['indices']),'index_return_pct':str(ret) if ret is not None else None,'sector_index_code':price.get('code'),'return_start_date':days[0],'return_end_date':day})
    known=sum((v['flow'] for v in sectors.values()),D(0));known_base=sum((v['base'] for v in sectors.values()),D(0));unknown_sum=sum((v['flow_cny'] for v in unknown.values()),D(0))
    if abs(total-known-unknown_sum)>D('.01'):raise ValueError('Current estimate does not conserve cash')
    dates=sorted({r['weight_date'] for r in weight_details.values()})
    out={'as_of':day,'baseline_date':days[0],'dates':days,'method':'latest_five_sessions_latest_available_index_weights_estimate','latest_only':True,'no_current_weights_backfilled_into_history':True,
        'sector_rows':rows,'candidate_etf_count':len(candidates),'included_etf_count':len(funds),'included_etf_codes':[f['etf_code'] for f in funds],'weighted_etf_count':len(edges),'weighted_index_count':len(weight_details),
        'reference_complete_domestic_etf_count':len(funds),'baseline_aum_cny':str(base_total),'input_flow_cny':str(total),'allocated_sector_flow_cny':str(known),'unknown_flow_cny':str(unknown_sum),'unknown_baseline_aum_cny':str(base_total-known_base),
        'sample_baseline_aum_coverage_pct':str(weighted_base/base_total*100) if base_total else None,'identified_baseline_weight_pct':str(known_base/weighted_base*100) if weighted_base else None,'identified_reference_baseline_aum_pct':str(known_base/base_total*100) if base_total else None,
        'weight_date_range':dates,'max_weight_age_calendar_days':max((r['weight_age_days'] for r in weight_details.values()),default=None),'unknown_breakdown':{k:{s:str(v) for s,v in row.items()} for k,row in unknown.items()},'fund_details':funds,'index_weight_details':list(weight_details.values()),'missing':missing,'conservation_error_cny':str(total-known-unknown_sum),
        'scope':'Existing mainland-equity candidate classification filtered by official region/declared underlying; not an audited historical whole-market roster. Passive verified tracking only is allocated; other cash stays unknown.',
        'limitations':['Index weights proxy ETF holdings; cash, derivatives and tracking differences not fully measured.','One composition snapshot applied to all five flow days; not actual daily stock purchases.','Only current observation has industry output; no one-year industry curve with current weights.','Economic dates are checked; original publication timestamps are not all verified.']}
    (ROOT/'latest-industry-estimate.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    (ROOT.parent/'data/generated/latest-industry-estimate.js').write_text('window.LATEST_INDUSTRY='+json.dumps(out,ensure_ascii=False,separators=(',',':'))+';',encoding='utf8')
    drill={'sectors':list(SW31_LABELS),'snapshots':[{'as_of':day,'funds':edges}],'method':out['method']}
    (ROOT/'latest-industry-drilldown.json').write_text(json.dumps(drill,ensure_ascii=False),encoding='utf8')
    (ROOT.parent/'data/generated/latest-industry-drilldown.js').write_text('window.INDUSTRY_DRILLDOWN='+json.dumps(drill,ensure_ascii=False,separators=(',',':'))+';',encoding='utf8')
    for filename,data in [('latest-industry-results.csv',rows),('latest-industry-funds.csv',funds),('latest-industry-weight-dates.csv',list(weight_details.values()))]:
        if data:
            with (ROOT.parent/'reports'/filename).open('w',encoding='utf-8-sig',newline='') as f:w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
    print({'as_of':day,'cash_etfs':len(funds),'weighted_etfs':len(edges),'weighted_indices':len(weight_details),'known_reference_pct':out['identified_reference_baseline_aum_pct'],'weight_dates':dates,'conservation_error':out['conservation_error_cny']})
if __name__=='__main__':main()
