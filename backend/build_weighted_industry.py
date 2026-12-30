"""Look through mapped domestic ETF flows using dated official index weights.

No dominance or recognition threshold gates a contribution. Index composition is
a proxy for ETF holdings, not evidence of purchases in the underlying stocks.
"""
import json
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from build_sector_crossborder import SW31_LABELS
ROOT=Path(__file__).resolve().parent
D=Decimal

def main():
    read=lambda name:json.loads((ROOT/name).read_text(encoding='utf8'))
    radar=read('rolling-radar-5d.json')['snapshots'][-1]
    etfs=read('rolling-etf-flows.json')['snapshots'][-1]
    if radar['as_of']!=etfs['as_of']:raise ValueError('ETF cash-flow dates differ')
    exposure=read('sw-industry-exposure.json')
    weights={(r['provider'],r['index_code']):r for r in exposure['records']}
    domestic={(r['official_index_code']) for r in read('official-mappings.json')['records']
              if r['product'].get('assetClassEn')=='Equity' and r['index_metadata'].get('regionEn')=='China Mainland'}
    flows={r[0]:r for r in etfs['rows']};missing=dict(etfs['missing'])
    def bucket():return {'flow':D(0),'base':D(0),'end':D(0),'etfs':set(),'groups':set()}
    sectors={s:bucket() for s in SW31_LABELS}
    unknown=bucket();rounding=bucket();unweighted=bucket();input_total=bucket()
    seen=set();details=[];excluded=[];missing_members=[]
    def add(b,f,base,end,w,codes,key):
        b['flow']+=f*w;b['base']+=base*w;b['end']+=end*w
        if w!=0:b['etfs'].update(codes);b['groups'].add(key)
    for group in radar['groups']:
        key=(group['index_provider'],group['index_code']);identity=':'.join(key)
        is_domestic=key[0]=='CSI' and key[1] in domestic or key[0]=='CNI' and not any(t in group['index_name'] for t in ('港股','香港','海外'))
        if not is_domestic:excluded.append(identity);continue
        codes=[c for c in group['member_codes'] if c in flows]
        missing_members.extend({'etf_code':c,'index_identity':identity,'reason':missing.get(c,'no_computable_etf_row')} for c in group['member_codes'] if c not in flows)
        if not codes:continue
        if seen.intersection(codes):raise ValueError('ETF counted under multiple index groups')
        seen.update(codes)
        amount=sum((D(str(flows[c][1])) for c in codes),D(0))
        base=sum((D(str(flows[c][2])) for c in codes),D(0))
        end=sum((D(str(flows[c][3])) for c in codes),D(0))
        add(input_total,amount,base,end,D(1),codes,identity)
        row=weights.get(key)
        reason='weight_file_unavailable' if not row else 'weight_date_after_observation' if any(d>radar['as_of'] for d in row['weight_dates']) else None
        if reason:
            add(unweighted,amount,base,end,D(1),codes,identity)
            details.append({'index_identity':identity,'etf_codes':codes,'net_flow_cny':str(amount),'status':reason});continue
        total=D(str(row['total_weight_pct']));known=sum((D(str(v)) for v in row['sector_weights_pct'].values()),D(0))
        unknown_weight=D(str(row['unknown_weight_pct']))
        if abs(known+unknown_weight-total)>D('.000001'):raise ValueError('Constituent weight reconciliation failed')
        for sector,value in row['sector_weights_pct'].items():
            if sector not in sectors:raise ValueError('Unknown SW sector')
            weight=D(str(value))/100
            if weight<0:raise ValueError('Negative constituent sector weight')
            add(sectors[sector],amount,base,end,weight,codes,identity)
        add(unknown,amount,base,end,unknown_weight/100,codes,identity)
        # Published rounded weights may not sum to exactly 100%; keep the signed
        # residual separate rather than scaling known weights to 100%.
        add(rounding,amount,base,end,(D(100)-known-unknown_weight)/100,codes,identity)
        details.append({'index_identity':identity,'etf_codes':codes,'net_flow_cny':str(amount),'status':'weighted',
                        'weight_dates':row['weight_dates'],'sector_weights_pct':row['sector_weights_pct'],
                        'unknown_weight_pct':str(unknown_weight),'published_total_weight_pct':str(total),
                        'cash_flow_input_complete':len(codes)==len(group['member_codes'])})
    def exported(label,b,force_observed=False):
        observed=force_observed or bool(b['etfs'])
        return {'label':label,'flow_cny':str(b['flow']) if observed else None,
                'baseline_aum_cny':str(b['base']) if observed else None,'end_aum_cny':str(b['end']) if observed else None,
                'flow_ratio_pct':str(b['flow']/b['base']*100) if b['base']>0 else None,
                'etf_count':len(b['etfs']),'index_count':len(b['groups']),
                'status':'observed_partial_market_coverage' if observed else 'no_contribution_in_covered_sample'}
    allocated=sum((b['flow'] for b in sectors.values()),D(0))
    error=input_total['flow']-allocated-unknown['flow']-unweighted['flow']-rounding['flow']
    if abs(error)>D('.01'):raise ValueError('Look-through flow does not conserve input')
    out={'schema_version':1,'as_of':radar['as_of'],'baseline_date':radar['baseline_date'],'dates':radar['dates'],
         'method':'official_index_weight_proxy_lookthrough','scope':'mapped_domestic_equity_etfs_including_broad_based_indices',
         'no_dominance_or_recognition_threshold':True,'historical_usage':'latest_snapshot_only_not_full_year_backfill',
         'sector_rows':[exported(s,b) for s,b in sectors.items()],
         'unknown_classification':exported('成分行业未知／非申万资产',unknown,bool(seen)),
         'missing_weight_files':exported('指数权重未取得／日期不可用',unweighted,bool(seen)),
         'weight_rounding':exported('权重文件尾差（不归一化）',rounding,bool(seen)),
         'input_total':exported('可计算境内股票ETF样本合计',input_total),
         'allocated_sector_flow_cny':str(allocated),'conservation_error_cny':str(error),
         'missing_etf_inputs':missing_members,'excluded_non_domestic_groups':excluded,'index_details':details,
         'limitations':['Index weights proxy actual ETF holdings; cash and tracking differences are not measured.',
                       'A dated composition snapshot applied to five-day cash flow is an estimate, not daily historical weights.',
                       'Source ETF/index mapping coverage is partial. No inferred zero flows for unobserved funds.',
                       'Sector flow decomposition is an analytical estimate, not a standardized regulatory flow statistic.']}
    payload=json.dumps(out,ensure_ascii=False,indent=2)
    (ROOT/'weighted-industry-exposure.json').write_text(payload,encoding='utf8')
    (ROOT.parent/'data/generated/weighted-industry-exposure.js').write_text('window.WEIGHTED_INDUSTRY='+json.dumps(out,ensure_ascii=False,separators=(',',':'))+';',encoding='utf8')
    print(json.dumps({'as_of':out['as_of'],'sector_contributions':sum(r['flow_cny'] is not None for r in out['sector_rows']),
                      'etfs':len(seen),'weighted_indices':sum(r['status']=='weighted' for r in details),
                      'input_flow_cny':str(input_total['flow']),'conservation_error_cny':str(error)}))

if __name__=='__main__':main()
