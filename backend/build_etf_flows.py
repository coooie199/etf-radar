"""Build five-day ETF-level flows, including stock ETFs pending index mapping."""
import json
import sqlite3
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from fund_status import inactive_dates as delist_dates
from event_rules import split_factors,confirmed_events,pending_split_dates

ROOT=Path(__file__).resolve().parent
D=Decimal


def read(name):
    return json.loads((ROOT/name).read_text(encoding='utf8'))


def main():
    radar=read('rolling-radar-5d.json')
    cni={r['etf_code']:r for r in read('cni-reviewed-candidates.json')['records']}
    meta={}
    for row in read('official-mappings.json')['records']:
        if row['product'].get('assetClassEn')!='Equity':continue
        meta[row['code']]={'code':row['code'],'name':row['name'],'kind':'中证映射',
                           'index_code':row['official_index_code'],'index_name':row['index_name']}
    for row in read('unmapped-etf-audit.json')['records']:
        if row['candidate_group'] not in ('stock_related_candidate','active_equity_no_tracking_index'):continue
        review=cni.get(row['code'])
        kind=('主动股票' if row['candidate_group']=='active_equity_no_tracking_index'
              else '国证候选' if review else '待指数映射')
        meta[row['code']]={'code':row['code'],'name':row['name'],'kind':kind,
                           'index_code':review['index_code'] if review else None,
                           'index_name':review['tracking_name'] if review else row['secondary_tracking_name']}
    db=sqlite3.connect(ROOT/'history.sqlite')
    shares=defaultdict(dict);nav=defaultdict(dict)
    for code,day,value in db.execute('SELECT code,date,shares FROM shares'):
        if code in meta:shares[code][day]=D(value)
    for code,day,value in db.execute('SELECT code,date,nav FROM nav'):
        if code in meta:nav[code][day]=D(value)
    db.close()
    first_share={code:min(rows) for code,rows in shares.items() if rows}
    factors=split_factors();events=confirmed_events()
    unverified={(r['code'],r['effective_date']) for r in read('corporate-actions.json')['records']
                if r.get('event_type')=='share_conversion' and (r['code'],r['effective_date']) not in factors}
    jump_path=ROOT/'share-nav-jump-candidates.json'
    if jump_path.exists():
        unverified.update((r['code'],r['effective_date']) for r in json.loads(jump_path.read_text(encoding='utf8'))['candidates'])
    unverified.update(pending_split_dates())
    dividend_dates={(r['code'],r['effective_date']) for r in read('corporate-actions.json')['records']
                    if r.get('event_type')=='cash_dividend'}
    dividend_dates.update((e['etf_code'],e['effective_date']) for e in events if e['kind']=='cash_dividend')
    snapshots=[]
    delisted=delist_dates()
    for source in radar['snapshots']:
        days=source['dates'];baseline=days[0]
        rows=[];missing=[]
        for code in sorted(meta):
            if days[-1]>=delisted.get(code,'9999-12-31'):continue
            if first_share.get(code,'9999')>baseline:
                if first_share.get(code,'9999')<=days[-1]:
                    missing.append([code,'基期前尚无交易所份额'])
                continue
            missing_shares=[day for day in days if day not in shares[code]]
            missing_nav=[day for day in days if day not in nav[code]]
            split=[day for day in days[1:] if (code,day) in unverified]
            if missing_shares or missing_nav or split:
                missing.append([code,'缺份额' if missing_shares else '缺净值' if missing_nav else '折算待核'])
                continue
            flow=sum(((shares[code][day]-shares[code][prev]*factors.get((code,day),D(1)))*nav[code][day]
                      for prev,day in zip(days,days[1:])),D(0))
            base=shares[code][baseline]*nav[code][baseline]
            end=shares[code][days[-1]]*nav[code][days[-1]]
            if base<=0:
                missing.append([code,'基期规模无效'])
                continue
            # A raw unit NAV drop on an ex-dividend date is not a total return.
            # Keep the fund flow, but leave its chart return absent until the
            # dividend amount is verified and can be incorporated consistently.
            has_dividend=any((code,day) in dividend_dates for day in days[1:])
            split_factor=D(1)
            for day in days[1:]:split_factor*=factors.get((code,day),D(1))
            nav_return=None if has_dividend else float((nav[code][days[-1]]*split_factor/nav[code][baseline]-1)*100)
            rows.append([code,float(flow),float(base),float(end),float(flow/base*100),nav_return])
        snapshots.append({'as_of':source['as_of'],'rows':rows,'missing':missing})
    output={'schema_version':1,'status':'stock_related_partial_audit',
            'meta':meta,'snapshots':snapshots,
            'note':'ETF chart x is split-adjusted unit NAV change; an ETF with a cash-dividend event remains in the flow list but has no chart x until dividend-adjusted return is verified. ETF flow uses shares and NAV even when the tracking index is unmapped.'}
    payload=json.dumps(output,ensure_ascii=False,separators=(',',':'))
    (ROOT/'rolling-etf-flows.json').write_text(payload,encoding='utf8')
    (ROOT.parent/'data'/'generated'/'rolling-etf-flows.js').write_text('window.ROLLING_ETF_FLOWS='+payload+';',encoding='utf8')
    latest=snapshots[-1]
    summary={'etf_universe':len(meta),'snapshots':len(snapshots),'latest_calculable':len(latest['rows']),
             'latest_missing':len(latest['missing']),
             'by_kind':dict(Counter(meta[r[0]]['kind'] for r in latest['rows']))}
    (ROOT/'etf-flow-coverage.json').write_text(json.dumps({'summary':summary,'latest_missing':latest['missing']},ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(summary,ensure_ascii=False))


if __name__=='__main__':main()
