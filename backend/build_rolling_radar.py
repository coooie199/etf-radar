"""Build auditable five-trading-day internal radar snapshots for available dates."""
import json
import sqlite3
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from fund_status import inactive_dates as delist_dates
from event_rules import split_factors,confirmed_events,dated_groups,window_mapping_changed,pending_split_dates

ROOT = Path(__file__).resolve().parent
ZERO = Decimal(0)
LATE_EXCLUDED = {'158060', '158091'}


def read_json(name):
    return json.loads((ROOT/name).read_text(encoding='utf-8'))


def load_inputs():
    db = sqlite3.connect(ROOT/'history.sqlite')
    dates = [r[0] for r in db.execute('SELECT DISTINCT date FROM shares ORDER BY date')]
    calendar=ROOT/'trading-calendar-secondary.json'
    if calendar.exists():
        trading=read_json(calendar.name)['dates']
        if max(trading)<dates[-1]:raise ValueError('Trading calendar does not cover latest share date')
        # Missing all-market share dates remain calendar days with missing
        # inputs, never silently turn a six-session span into a five-day flow.
        dates=[d for d in trading if dates[0]<=d<=dates[-1]]
    shares = defaultdict(dict)
    nav = defaultdict(dict)
    for code,day,value in db.execute('SELECT code,date,shares FROM shares'):
        shares[code][day] = Decimal(value)
    for code,day,value in db.execute('SELECT code,date,nav FROM nav'):
        nav[code][day] = Decimal(value)
    prices = defaultdict(dict)
    for code,day,value in db.execute('SELECT code,date,close FROM idx'):
        prices[code][day] = Decimal(value)
    db.close()
    for path in (ROOT/'industry-raw'/'cni-index').glob('*.json'):
        response = json.loads(path.read_text(encoding='utf-8'))['response']['data']
        pos = {name:i for i,name in enumerate(response['item'])}
        for row in response['data']:
            prices[path.stem][row[pos['timestamp']]] = Decimal(str(row[pos['close']]))
    return dates,shares,nav,prices


def load_mappings():
    groups=defaultdict(list)
    ledger=ROOT/'etf-index-sector-ledger.json'
    enhanced={r['etf_code'] for r in read_json(ledger.name)['records'] if r.get('relation_type')=='enhanced_benchmark'} if ledger.exists() else set()
    csi=[m for m in read_json('official-mappings.json')['records']
         if m['product'].get('assetClassEn')=='Equity' and m['code'] not in enhanced]
    for m in csi:
        groups[m['official_index_code']].append({
            'code':m['code'],'listed':m['product']['inceptionDate'],
            'provider':'CSI','index_name':m['index_name'],
            'index_class':m['index_metadata'].get('indexClassifyEn'),
            'mapping_evidence':'official_current'})
    cni=read_json('cni-reviewed-candidates.json')['records']
    for m in cni:
        if m['etf_code'] in LATE_EXCLUDED or m['etf_code'] in enhanced:continue
        groups[m['index_code']].append({
            'code':m['etf_code'],'listed':m['listed'],
            'provider':'CNI','index_name':m['tracking_name'],
            'index_class':'CNI','mapping_evidence':m['evidence_tier']})
    from review_overrides import seed_groups
    seed_groups(groups)
    return groups,len(csi),len(cni)


def build():
    dates,shares,nav,prices=load_inputs()
    mappings,csi_count,cni_count=load_mappings()
    actions=read_json('corporate-actions-machine-checked.json')['records']
    factors=split_factors();events=confirmed_events()
    candidates=read_json('corporate-actions.json')['records']
    unverified={(r['code'],r['effective_date']) for r in candidates
                if r.get('event_type')=='share_conversion' and (r['code'],r['effective_date']) not in factors}
    jump_path=ROOT/'share-nav-jump-candidates.json'
    if jump_path.exists():
        unverified.update((r['code'],r['effective_date']) for r in json.loads(jump_path.read_text(encoding='utf8'))['candidates'])
    unverified.update(pending_split_dates())
    changes=defaultdict(set)
    for row in read_json('verified-mapping-changes.json')['records']:
        changes[row['official_index_code']].add(row['effective_date'])
    for row in read_json('cni-index-regime-events.json')['records']:
        changes[row['index_code']].add(row['effective_date'])

    snapshots=[]
    first_share={code:min(rows) for code,rows in shares.items() if rows}
    delisted=delist_dates()
    for end_pos in range(5,len(dates)):
        window=dates[end_pos-5:end_pos+1]
        baseline,as_of=window[0],window[-1]
        groups=[]
        for index_code,all_members in dated_groups(mappings,as_of,events).items():
            members=[m for m in all_members if m['listed']<=baseline and first_share.get(m['code'],'9999')<=baseline
                     and as_of<delisted.get(m['code'],'9999-12-31')]
            deferred=[m['code'] for m in all_members if m['listed']<=as_of
                      and (m['listed']>baseline or first_share.get(m['code'],'9999')>baseline)]
            if not members:continue
            point0,point1=prices[index_code].get(baseline),prices[index_code].get(as_of)
            reasons=[]; missing_details=[]
            if point0 is None or point1 is None:
                reasons.append('index_endpoint_missing')
            if any(baseline<day<=as_of for day in changes[index_code]):
                reasons.append('known_index_change')
            if any(window_mapping_changed(m['code'],baseline,as_of,events) for m in members):reasons.append('known_index_change')
            flow=base_aum=end_aum=ZERO
            computed=[]
            for member in members:
                code=member['code']
                missing_shares=[day for day in window if day not in shares[code]]
                missing_nav=[day for day in window if day not in nav[code]]
                bad_splits=[day for day in window[1:] if (code,day) in unverified]
                if missing_shares or missing_nav or bad_splits:
                    if missing_shares or missing_nav:reasons.append('share_or_nav_missing')
                    if bad_splits:reasons.append('split_unverified')
                    missing_details.append({'etf_code':code,'share_dates':missing_shares,
                                            'nav_dates':missing_nav,'split_dates':bad_splits})
                    continue
                computed.append(code)
                base_aum+=shares[code][baseline]*nav[code][baseline]
                end_aum+=shares[code][as_of]*nav[code][as_of]
                for previous,day in zip(window,window[1:]):
                    flow+=(shares[code][day]-shares[code][previous]*factors.get((code,day),Decimal(1)))*nav[code][day]
            complete=not reasons and len(computed)==len(members) and base_aum>0
            first=members[0]
            groups.append({'index_code':index_code,'index_name':first['index_name'],
                           'index_provider':first['provider'],'index_class':first['index_class'],
                           'member_count':len(members),'computed_members':len(computed),
                           'member_codes':[m['code'] for m in members],
                           'excluded_delisted_member_codes':[m['code'] for m in all_members if as_of>=delisted.get(m['code'],'9999-12-31')],
                           'deferred_new_member_codes':deferred,
                           'complete':complete,'missing_reasons':sorted(set(reasons)),
                           'missing_details':missing_details,
                           'index_return_pct':float((point1/point0-1)*100) if point0 and point1 else None,
                           'net_flow_cny':float(flow) if complete else None,
                           'baseline_aum_cny':float(base_aum) if complete else None,
                           'end_aum_cny':float(end_aum) if complete else None,
                           'flow_ratio_pct':float(flow/base_aum*100) if complete else None})
        snapshots.append({'as_of':as_of,'baseline_date':baseline,'dates':window,
                          'complete_groups':sum(g['complete'] for g in groups),'groups':groups})
    latest=snapshots[-1]
    summary={'official_csi_equity_etfs':csi_count,'cni_reviewed_current_candidates':cni_count,
             'cni_late_listing_deferred':len(LATE_EXCLUDED),
             'cni_candidates_included_in_chart':cni_count-len(LATE_EXCLUDED),
             'stock_related_without_csi_mapping':503,'active_stock_without_tracking_index':18,
             'passive_stock_other_mapping_pending':252,
             'latest_complete_csi_groups':sum(g['complete'] and g['index_provider']=='CSI' for g in latest['groups']),
             'latest_complete_cni_groups':sum(g['complete'] and g['index_provider']=='CNI' for g in latest['groups'])}
    return {'schema_version':3,'status':'partial_mapping_internal','window_trading_days':5,
            'first_share_date':dates[0],'last_share_date':dates[-1],
            'snapshots':snapshots,'audit_summary':summary,
            'limitations':['当前及两端文件映射尚未证明全年逐日有效期',
                           '国证只纳入233只已复核候选中的231只；另外252只被动股票ETF待映射',
                           '中证与国证指数类别不能直接等同31个行业',
                           '缺失记录和未核实折算不填零；完整仅指当前已映射成员输入完整']}


def main():
    output=build()
    path=ROOT/'rolling-radar-5d.json'
    payload=json.dumps(output,ensure_ascii=False,separators=(',',':'))
    path.write_text(payload,encoding='utf-8')
    (ROOT.parent/'data'/'generated'/'rolling-radar-5d.js').write_text('window.ROLLING_RADAR='+payload+';',encoding='utf-8')
    latest=output['snapshots'][-1]
    reviewed={r['etf_code'] for r in read_json('cni-reviewed-candidates.json')['records']}
    unmapped=read_json('unmapped-etf-audit.json')['records']
    other_passive=sorted(r['code'] for r in unmapped
                         if r['candidate_group']=='stock_related_candidate' and r['code'] not in reviewed)
    active=sorted(r['code'] for r in unmapped if r['candidate_group']=='active_equity_no_tracking_index')
    report={'as_of':latest['as_of'],'baseline_date':latest['baseline_date'],
            'total_groups':len(latest['groups']),'complete_groups':latest['complete_groups'],
            'incomplete_reasons':dict(Counter(reason for g in latest['groups'] for reason in g['missing_reasons'])),
            'incomplete_groups':[{'provider':g['index_provider'],'index_code':g['index_code'],
                                  'index_name':g['index_name'],'reasons':g['missing_reasons'],
                                  'missing_details':g['missing_details'],'member_codes':g['member_codes']}
                                 for g in latest['groups'] if not g['complete']],
            'deferred_new_members':[{'index_code':g['index_code'],'etf_codes':g['deferred_new_member_codes']}
                                    for g in latest['groups'] if g['deferred_new_member_codes']],
            'unmapped_passive_stock_etfs':len(other_passive),'unmapped_passive_codes':other_passive,
            'active_stock_without_index':len(active),'active_codes':active,
            'deferred_new_listing_codes':sorted(LATE_EXCLUDED)}
    gap_payload=json.dumps(report,ensure_ascii=False,indent=2)
    (ROOT/f'radar-data-gaps-{latest["as_of"]}.json').write_text(gap_payload,encoding='utf-8')
    (ROOT/'radar-data-gaps-latest.json').write_text(gap_payload,encoding='utf-8')
    print(json.dumps({'snapshots':len(output['snapshots']),'first_as_of':output['snapshots'][0]['as_of'],
                      'last_as_of':latest['as_of'],'latest_complete_groups':latest['complete_groups'],
                      'csi_complete':output['audit_summary']['latest_complete_csi_groups'],
                      'cni_complete':output['audit_summary']['latest_complete_cni_groups'],
                      'output_bytes':path.stat().st_size},ensure_ascii=False))


if __name__=='__main__':main()
