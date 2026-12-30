"""Independent cash-flow samples and complete weighted decomposition checks."""
import json,random,sqlite3
from collections import defaultdict
from decimal import Decimal as D
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def main():
    read=lambda name:json.loads((ROOT/name).read_text(encoding='utf8'))
    x=read('weighted-industry-exposure.json');radar=read('rolling-radar-5d.json')['snapshots'][-1]
    factors={(r['code'],r['effective_date']):D(r['shares_per_old_share']) for r in read('corporate-actions-machine-checked.json')['records']
             if r.get('verification_status','').startswith('issuer_announcement_')}
    rows=[r for r in x['index_details'] if r['status']=='weighted']
    if not rows:
        if read('rolling-etf-flows.json')['snapshots'][-1]['rows']:raise AssertionError('Unexpected empty weighted output despite ETF inputs')
        if any(r['flow_cny'] is not None for r in x['sector_rows']):raise AssertionError('Missing input represented as zero sector flow')
        result={'as_of':x['as_of'],'status':'empty_snapshot_missing_inputs_validated','raw_db_sample_indices':[],
                'all_weighted_indices_rechecked':0,'issues':0,'note':'No amounts independently sampled for this empty date; use two-view-verification.json for the last usable date.'}
        (ROOT/'weighted-industry-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
        print(result);return
    sample=random.Random(20261226).sample(rows,min(10,len(rows)))
    db=sqlite3.connect(ROOT/'history.sqlite');largest=D(0)
    for group in sample:
        amount=D(0)
        for code in group['etf_codes']:
            s=dict(db.execute('select date,shares from shares where code=? and date between ? and ?',(code,x['dates'][0],x['dates'][-1])))
            n=dict(db.execute('select date,nav from nav where code=? and date between ? and ?',(code,x['dates'][0],x['dates'][-1])))
            for previous,day in zip(x['dates'],x['dates'][1:]):amount+=(D(s[day])-D(s[previous])*factors.get((code,day),D(1)))*D(n[day])
        error=abs(amount-D(group['net_flow_cny']));largest=max(largest,error)
        if error>D('.01'):raise AssertionError('Raw flow sample failed: '+group['index_identity'])
    db.close()
    sectors=defaultdict(lambda:D(0));unknown=D(0);rounding=D(0);under60=under90=0
    for group in rows:
        flow=D(group['net_flow_cny']);known=D(0)
        for sector,w in group['sector_weights_pct'].items():
            weight=D(str(w));sectors[sector]+=flow*weight/100;known+=weight
        unknown+=flow*D(group['unknown_weight_pct'])/100
        rounding+=flow*(100-known-D(group['unknown_weight_pct']))/100
        under60+=max(group['sector_weights_pct'].values(),default=0)<60
        under90+=known<90
    for row in x['sector_rows']:
        if row['flow_cny'] is not None and abs(D(row['flow_cny'])-sectors[row['label']])>D('.01'):raise AssertionError('Sector decomposition mismatch')
    if abs(unknown-D(x['unknown_classification']['flow_cny']))>D('.01'):raise AssertionError('Unknown component scaled incorrectly')
    if abs(rounding-D(x['weight_rounding']['flow_cny']))>D('.01'):raise AssertionError('Rounding component lost')
    if not under60 or not under90:raise AssertionError('Expected low-dominance/partially classified examples in this fixture')
    source_incomplete={g['index_provider']+':'+g['index_code'] for g in radar['groups'] if 'index_endpoint_missing' in g['missing_reasons']}
    price_not_required=len(source_incomplete.intersection(r['index_identity'] for r in rows))
    if not price_not_required:raise AssertionError('Cash-flow calculation still gated on index price')
    result={'as_of':x['as_of'],'raw_db_sample_indices':[r['index_identity'] for r in sample],'max_sample_cash_error_cny':str(largest),
            'all_weighted_indices_rechecked':len(rows),'below_60pct_largest_sector_included':under60,
            'below_90pct_classified_weight_included':under90,'indices_included_without_price_endpoints':price_not_required,
            'conservation_error_cny':x['conservation_error_cny'],'issues':0}
    (ROOT/'weighted-industry-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(result))

if __name__=='__main__':main()
