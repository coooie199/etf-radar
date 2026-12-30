"""Separate historical-disclosure proxy. Never writes strict PIT data.

ETF cash flows follow the daily share-change/end-of-day NAV convention.
Allocating flows through stale disclosed holdings is a PROJECT ESTIMATE,
not an industry standard for identifying actual stock purchases or transfers.
"""
import csv,json,sqlite3,os
from collections import defaultdict
from datetime import date
from decimal import Decimal as D
from pathlib import Path
from build_sector_crossborder import SW31_LABELS
from event_rules import split_factors,confirmed_events,prior_report_after_event,pending_split_dates
from fund_status import inactive_dates as delist_dates

ROOT=Path(__file__).resolve().parent
FULL=os.getenv('ETF_HISTORY_FULL_REPORT')=='1'
def read(name):return json.loads((ROOT/name).read_text(encoding='utf8'))

def eligible_report(reports,day):
    # Date-only publication: conservative next-day eligibility. This does not
    # establish original publication/revision visibility for strict PIT.
    options=[r for r in reports if r['economic_date']<=day and r['published_date']<day]
    if FULL:options=[r for r in options if r['coverage_kind'] in ('full_annual','full_semiannual')]
    return max(options,key=lambda r:(r['economic_date'],r['published_date'])) if options else None

def build():
    history=read('historical-report-industry.json');by_fund=defaultdict(list)
    for report in history['holdings_records']:by_fund[report['etf_code']].append(report)
    plan=read('historical-holdings/report-plan.json')
    codes=sorted(set(plan['target_codes'])|set(by_fund));pit=defaultdict(list)
    reference_codes={r['etf_code'] for r in read('etf-index-sector-ledger.json')['records'] if r.get('asset_bucket')=='domestic_equity'}
    reference_flows={s['as_of']:s for s in read('rolling-etf-flows.json')['snapshots']}
    prices={r['sector']:r for r in read('sw-industry-price-history.json')['records']}
    for row in read('sw-industry-pit-intervals.json')['records']:pit[row['stock_code']].append(row)
    factors=split_factors();events=confirmed_events();delisted=delist_dates()
    unresolved={(r['code'],r['effective_date']) for r in read('corporate-actions.json')['records']
                if r.get('event_type')=='share_conversion' and (r['code'],r['effective_date']) not in factors}
    jump_path=ROOT/'share-nav-jump-candidates.json'
    if jump_path.exists():unresolved.update((r['code'],r['effective_date']) for r in read(jump_path.name)['candidates'])
    unresolved.update(pending_split_dates())
    db=sqlite3.connect(ROOT/'history.sqlite')
    shares={code:dict(db.execute('select date,shares from shares where code=?',(code,))) for code in codes}
    navs={code:dict(db.execute('select date,nav from nav where code=?',(code,))) for code in codes};db.close()
    weight_cache={}
    def weights(report,day):
        key=(report['document_id'],day)
        if key not in weight_cache:
            sector=defaultdict(lambda:D(0))
            for stock in report['constituents']:
                rows=[r for r in pit[stock['stock_code']] if r['sector'] and r['in_date']<=day and (not r['out_date'] or day<r['out_date'])]
                if stock['identity_name_confirmed'] and len(rows)==1:sector[rows[0]['sector']]+=D(stock['net_asset_weight_pct'])/100
            limit=D(report['reported_stock_weight_pct'])/100
            if limit>1 and not report.get('above_100_nav_accounting'):raise ValueError('Above-100 NAV weights without accounting evidence')
            if not D(0)<=sum(sector.values(),D(0))<=limit:raise ValueError('Invalid observed weights; no normalization permitted')
            weight_cache[key]=dict(sector)
        return weight_cache[key]
    snapshots=[];trace_count=0;csvrows=[];coverage_rows=[]
    trace_path=ROOT/('full-report-industry-trace.json' if FULL else 'disclosed-industry-trace.json')
    trace_temp=trace_path.with_suffix('.json.tmp')
    trace_stream=trace_temp.open('w',encoding='utf8');trace_stream.write('[')
    for snapshot in read('rolling-radar-5d.json')['snapshots']:
        days=snapshot['dates'];day=days[-1]
        ref=[r for r in reference_flows[day]['rows'] if r[0] in reference_codes]
        reference_base=sum((D(str(r[2])) for r in ref),D(0))
        sectors={s:{'flow':D(0),'base':D(0),'end':D(0),'codes':set()} for s in SW31_LABELS}
        dates_used=set()
        total=D(0);base_total=D(0);missing=[];details=[];ages=[]
        unknown_parts={k:{'flow_cny':D(0),'baseline_aum_cny':D(0)} for k in ('reported_foreign_holdings','reported_stock_industry_unresolved','undisclosed_other_assets_and_rounding')}
        def unknown_weights(report,known):
            foreign=D(report.get('reported_foreign_weight_pct','0'))/100
            unresolved_stock=D(report['reported_stock_weight_pct'])/100-known
            return {'reported_foreign_holdings':foreign,'reported_stock_industry_unresolved':unresolved_stock,
                    'undisclosed_other_assets_and_rounding':1-known-foreign-unresolved_stock}
        for code in codes:
            if day>=delisted.get(code,'9999-12-31'):missing.append({'etf_code':code,'reason':'inactive_delisted_or_liquidating_as_of_observation'});continue
            if any((code,d) in unresolved for d in days[1:]):missing.append({'etf_code':code,'reason':'unresolved_share_conversion'});continue
            if shares[code] and days[0]<min(shares[code]):missing.append({'etf_code':code,'reason':'baseline_before_share_series_start'});continue
            reports=[eligible_report(by_fund[code],d) for d in days]
            if any(r is None for r in reports):missing.append({'etf_code':code,'reason':'no_prior_published_report'});continue
            if any(not prior_report_after_event(r,code,d,events) for r,d in zip(reports,days)):
                missing.append({'etf_code':code,'reason':'tracking_change_needs_post_event_holdings'});continue
            if any(d not in shares[code] or d not in navs[code] for d in days):missing.append({'etf_code':code,'reason':'missing_same_date_shares_or_nav'});continue
            base=D(shares[code][days[0]])*D(navs[code][days[0]])
            if base<=0:missing.append({'etf_code':code,'reason':'nonpositive_baseline_aum'});continue
            fund_total=D(0);base_weights=weights(reports[0],days[0])
            for reason,w in unknown_weights(reports[0],sum(base_weights.values(),D(0))).items():unknown_parts[reason]['baseline_aum_cny']+=base*w
            for s,w in base_weights.items():sectors[s]['base']+=base*w;sectors[s]['codes'].add(code)
            evidence=[]
            for previous,d,report in zip(days,days[1:],reports[1:]):
                cash=(D(shares[code][d])-D(shares[code][previous])*factors.get((code,d),D(1)))*D(navs[code][d])
                fund_total+=cash;wts=weights(report,d)
                for reason,w in unknown_weights(report,sum(wts.values(),D(0))).items():unknown_parts[reason]['flow_cny']+=cash*w
                for s,w in wts.items():sectors[s]['flow']+=cash*w;sectors[s]['codes'].add(code)
                age=(date.fromisoformat(d)-date.fromisoformat(report['economic_date'])).days;ages.append(age)
                evidence.append({'date':d,'previous_date':previous,'cash_cny':str(cash),'report_id':report['document_id'],
                    'report_economic_date':report['economic_date'],'published_date':report['published_date'],
                    'weight_age_calendar_days':age,'identified_weight_pct':str(sum(wts.values(),D(0))*100),
                    'sector_weights':{s:str(w) for s,w in wts.items()}})
            dates_used.update(r['economic_date'] for r in reports)
            end=D(shares[code][day])*D(navs[code][day])
            for s,w in wts.items():sectors[s]['end']+=end*w
            total+=fund_total;base_total+=base
            details.append(code)
            if trace_count:trace_stream.write(',')
            json.dump({'as_of':day,'etf_code':code,'baseline_aum_cny':str(base),'baseline_report_id':reports[0]['document_id'],
                       'baseline_sector_weights':{s:str(w) for s,w in base_weights.items()},'daily':evidence},trace_stream,ensure_ascii=False,separators=(',',':'))
            trace_count+=1
        known=sum((s['flow'] for s in sectors.values()),D(0));known_base=sum((s['base'] for s in sectors.values()),D(0))
        rows=[]
        for label,v in sectors.items():
            price=prices.get(label,{});series=price.get('prices',{})
            return_pct=(D(series[day])/D(series[days[0]])-1)*100 if day in series and days[0] in series else None
            row={'label':label,'flow_cny':str(v['flow']) if v['codes'] else None,'baseline_aum_cny':str(v['base']) if v['codes'] else None,
                 'flow_ratio_pct':str(v['flow']/v['base']*100) if v['base']>0 else None,'etf_count':len(v['codes']),
                 'index_return_pct':str(return_pct) if return_pct is not None else None,'sector_index_code':price.get('code'),
                 'return_start_date':days[0],'return_end_date':day,'return_currency':'CNY','return_kind':'SW2021_price_index'}
            row['end_aum_cny']=str(v['end']) if v['codes'] else None
            rows.append(row);csvrows.append({'as_of':day,**row,'method':'lagged_disclosed_holdings_proxy_not_daily_actual'})
        snapshots.append({'as_of':day,'baseline_date':days[0],'sector_rows':rows,'included_etf_codes':details,
            'included_etf_count':len(details),'candidate_etf_count':len(codes),'missing':missing,
            'input_flow_cny':str(total) if details else None,'baseline_aum_cny':str(base_total) if details else None,
            'identified_baseline_weight_pct':str(known_base/base_total*100) if base_total else None,
            'unknown_flow_cny':str(total-known) if details else None,'unknown_baseline_aum_cny':str(base_total-known_base) if details else None,
            'unknown_breakdown':{reason:{k:str(v) if details else None for k,v in values.items()} for reason,values in unknown_parts.items()},
            'max_weight_age_calendar_days':max(ages) if ages else None,'strict_daily_pit_ready':False})
        snapshots[-1].update(dates=days,weight_date_range=sorted(dates_used),reference_complete_domestic_etf_count=len(ref),reference_baseline_aum_cny=str(reference_base),
            sample_baseline_aum_coverage_pct=str(base_total/reference_base*100) if reference_base else None,
            identified_reference_baseline_aum_pct=str(known_base/reference_base*100) if reference_base else None,
            reference_pool_note='现有境内分类池的窗口完整样本；不是已审定的历史全市场名录')
        missing_by={r['etf_code']:r['reason'] for r in missing}
        coverage_rows.extend({'as_of':day,'etf_code':code,'included':code in details,
                              'reason':'' if code in details else missing_by.get(code,'not_included_unclassified')} for code in codes)
        if len(snapshots)%25==0:print({'windows_processed':len(snapshots),'fund_windows':trace_count,'as_of':day},flush=True)
    out={'method':'lagged_disclosed_holdings_proxy_not_daily_actual','no_current_weight_backfill':True,
         'publication_rule':'published_date strictly before allocation date; date-only next-calendar-day eligibility',
         'not_strict_as_known_pit':True,'weight_drift_adjusted':False,'candidate_etf_codes':codes,'snapshots':snapshots,
         'cash_input_visibility':'retrospective_same_date_shares_nav; historical original release timestamps not verified',
         'limits':['样本并非全市场，不得从样本推断全行业总流入','历史披露权重冻结至新报告可用，未校正价格漂移及调仓',
                   '季报前十大未归一化，未披露及非股票资产保留未知','披露日期是现存文件所载日期，原始修订可见性未完备',
                   '流向是申赎的行业敞口代理，不是股票买卖额或资金跨行业转账证明']}
    out['allocation_policy']='latest_published_full_annual_or_semiannual_frozen_proxy' if FULL else 'latest_published_report_including_top10'
    (ROOT/('full-report-industry-history.json' if FULL else 'disclosed-industry-history.json')).write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    trace_stream.write(']');trace_stream.close();trace_temp.replace(trace_path)
    (ROOT.parent/('data/generated/full-report-industry-history.js' if FULL else 'data/generated/disclosed-industry-history.js')).write_text(('window.FULL_REPORT_HISTORY=' if FULL else 'window.DISCLOSED_INDUSTRY_HISTORY=')+json.dumps(out,ensure_ascii=False,separators=(',',':'))+';',encoding='utf8')
    with (ROOT.parent/'reports'/('industry-full-report-history.csv' if FULL else 'industry-disclosed-history.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(csvrows[0]));writer.writeheader();writer.writerows(csvrows)
    with (ROOT.parent/'reports'/('industry-full-report-coverage.csv' if FULL else 'industry-etf-window-coverage.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(coverage_rows[0]));writer.writeheader();writer.writerows(coverage_rows)
    print({'windows':len(snapshots),'windows_with_sample':sum(s['included_etf_count']>0 for s in snapshots),'candidate_etfs':len(codes),
           'first_sample_count':snapshots[0]['included_etf_count'],'last_sample_count':snapshots[-1]['included_etf_count'],'strict_daily_completed':0})
    return out
if __name__=='__main__':build()
