"""Export the provenance of ETF -> index -> provisional display category."""
import json
from collections import defaultdict,Counter
from pathlib import Path
from build_sector_crossborder import sector_label
from code_identity import index_identity
ROOT=Path(__file__).resolve().parent
def main():
    read=lambda name:json.loads((ROOT/name).read_text(encoding='utf8'))
    official_rows=read('official-mappings.json')['records']
    official={r['code']:r for r in official_rows}
    candidates=defaultdict(list)
    for r in official_rows:candidates[r['code']].append({'provider':'CSI','code':r['official_index_code'],'name':r['index_name'],'source':r['source']})
    cni={r['etf_code']:r for r in read('cni-reviewed-candidates.json')['records']}
    provider_conflicts=defaultdict(list)
    cni_product_path=ROOT/'official-cni-product-mappings.json'
    if cni_product_path.exists():
        for row in json.loads(cni_product_path.read_text(encoding='utf8'))['records']:
            prior=cni.get(row['etf_code'])
            if prior and prior['index_code']!=row['index_code']:
                provider_conflicts[row['etf_code']].append(row);continue
            cni[row['etf_code']]={**(prior or {}),**row,'document_latest':row['source']}
    benchmark_path=ROOT/'enhanced-benchmark-mappings.json'
    benchmarks={r['etf_code']:r for r in json.loads(benchmark_path.read_text(encoding='utf8'))['records']} if benchmark_path.exists() else {}
    hsi_path=ROOT/'official-hsi-relationships.json'
    hsi={r['etf_code']:r for r in json.loads(hsi_path.read_text(encoding='utf8'))['records']} if hsi_path.exists() else {}
    nasdaq_path=ROOT/'official-nasdaq-relationships.json'
    if nasdaq_path.exists():
        for r in json.loads(nasdaq_path.read_text(encoding='utf8'))['records']:
            if r['etf_code'] in hsi:raise ValueError('Conflicting external provider proof')
            hsi[r['etf_code']]=r
    additional_path=ROOT/'additional-provider-relationships.json'
    if additional_path.exists():
        for r in json.loads(additional_path.read_text(encoding='utf8'))['records']:
            if r['etf_code'] in hsi:raise ValueError('Conflicting additional provider proof')
            hsi[r['etf_code']]=r
    ftse_path=ROOT/'official-ftse-product-mappings.json'
    if ftse_path.exists():
        for r in json.loads(ftse_path.read_text(encoding='utf8'))['records']:
            if r['etf_code'] in hsi:raise ValueError('Conflicting FTSE provider proof')
            hsi[r['etf_code']]=r
    csi_extension_path=ROOT/'csi-issuer-extensions.json'
    if csi_extension_path.exists():
        for r in json.loads(csi_extension_path.read_text(encoding='utf8'))['records']:
            if r['etf_code'] in hsi:raise ValueError('Conflicting CSI issuer evidence')
            hsi[r['etf_code']]=r
    # Issuer price index declaration, lines 86–87, and Nasdaq linked product.
    doc='AN202612241833101641'
    proof_path=ROOT/'announcement-evidence/documents'/f'{doc}.txt'
    proof=proof_path.read_text(encoding='utf8') if proof_path.exists() else ''
    provider_path=ROOT/'NDXTMC-evidence.html'
    if '159509' in proof and '纳斯达克科技市值加权指数（价格指数）' in proof and provider_path.exists() and 'Invesco Great Wall - NDXTMC ETF' in provider_path.read_text(encoding='utf8'):
        hsi['159509']=dict(etf_code='159509',provider='NASDAQ',index_code='NDXTMC',index_name='纳斯达克科技市值加权指数（价格指数）',asset_bucket='crossborder_equity',relation_type='tracking',mapping_status='issuer_and_nasdaq_product',source=f'https://pdf.dfcfw.com/pdf/H2_{doc}_1.pdf',provider_source='https://indexes.nasdaqomx.com/Index/Overview/NDXTMC')
    elif (ROOT/'etf-index-sector-ledger.json').exists():
        # A clean public checkout retains the reviewed relationship and source
        # URLs, without redistributing the third-party PDF/HTML itself.
        prior=next((r for r in read('etf-index-sector-ledger.json')['records'] if r['etf_code']=='159509' and r['verification_status']=='verified'),None)
        if prior and prior['index_code']=='NDXTMC' and prior['mapping_source']==f'https://pdf.dfcfw.com/pdf/H2_{doc}_1.pdf':
            hsi['159509']=dict(etf_code='159509',provider='NASDAQ',index_code='NDXTMC',index_name=prior['index_name'],asset_bucket=prior['asset_bucket'],relation_type='tracking',mapping_status=prior['mapping_status'],source=prior['mapping_source'],provider_source=prior['provider_source'])
    extension_path=ROOT/'verified-target-extensions.json'
    if extension_path.exists():
        for r in read(extension_path.name)['records']:
            if r['etf_code'] in hsi and hsi[r['etf_code']]['index_code']!=r['index_code']:raise ValueError('Conflicting exact-target evidence')
            hsi[r['etf_code']]=r
    for r in hsi.values():candidates[r['etf_code']].append({'provider':r['provider'],'code':r['index_code'],'name':r['index_name'],'source':r['source']})
    for r in cni.values():candidates[r['etf_code']].append({'provider':'CNI','code':r['index_code'],'name':r['tracking_name'],'source':r.get('document_latest') or r.get('document_baseline')})
    for etf,rows in provider_conflicts.items():
        for r in rows:candidates[etf].append({'provider':'CNI','code':r['index_code'],'name':r['tracking_name'],'source':r['source']})
    groups={c:g for g in read('rolling-radar-5d.json')['snapshots'][-1]['groups'] for c in g['member_codes']}
    profiles={p.stem:json.loads(p.read_text(encoding='utf8')) for p in (ROOT/'profiles').glob('*.json')}
    exposure_path=ROOT/'sw-industry-exposure.json'
    exposure={(r['provider'],r['index_code']):r for r in json.loads(exposure_path.read_text(encoding='utf8'))['records']} if exposure_path.exists() else {}
    records=[]
    review_path=ROOT/'remaining-mapping-audit.json'
    reviews={r['etf_code']:r for r in json.loads(review_path.read_text(encoding='utf8'))['records']} if review_path.exists() else {}
    for fund in read('universe.json')['universe']:
        code=fund['code'].strip();o=official.get(code);c=cni.get(code);p=profiles.get(code,{});g=groups.get(code)
        b=benchmarks.get(code) if not o and not c else None
        e=hsi.get(code) if not o and not c and not b else None
        provider='CSI' if o or b else 'CNI' if c else e['provider'] if e else None
        enhanced=bool(b or (e and e['relation_type']=='enhanced_benchmark'))
        fund_type=p.get('fund_type') or ''
        asset_bucket=e['asset_bucket'] if e else 'crossborder_equity' if '海外' in fund_type else 'bond' if '固收' in fund_type else 'money' if '货币' in fund_type else 'commodity' if '其他' in fund_type and any(s in (p.get('tracking_name') or '') for s in ('黄金','上海金','期货','豆粕')) else 'domestic_equity' if '股票' in fund_type else 'unclassified'
        index=o['official_index_code'] if o else c['index_code'] if c else b['index_code'] if b else e['index_code'] if e else None
        choices=list(candidates[code])
        if b:choices.append({'provider':'CSI','code':b['index_code'],'name':b['index_name'],'source':b['source'],'relation_type':'enhanced_benchmark'})
        conflict=len({(r['provider'],r['code']) for r in choices})>1
        if conflict:index=None
        category=sector_label(g) if g else None
        sw=exposure.get((provider,index)) if not enhanced else None
        no_index=not index and ('无跟踪' in (p.get('tracking_name') or '') or '货币' in (p.get('fund_type') or ''))
        records.append({'etf_code':code,'name':fund['name'],'exchange':fund['exchange'],
                        'pending_review':{'reason_zh':reviews[code]['reason_zh'],'issuer_tracking_name_found':reviews[code]['issuer_tracking_name_found'],'last_shares_date':reviews[code]['last_shares_date']} if code in reviews and not (o or c or b or e) else None,
                        'index_code':index,'index_identity':index_identity(index,provider) if index else None,
                        'index_name':o['index_name'] if o else c['tracking_name'] if c else b['index_name'] if b else e['index_name'] if e else p.get('tracking_name'),
                        'relation_type':'enhanced_benchmark' if enhanced else 'tracking_or_candidate',
                        'mapping_status':o['mapping_status'] if o else c['evidence_tier'] if c else 'official_enhanced_benchmark' if b else e['mapping_status'] if e else 'unverified',
                        'mapping_source':o['source'] if o else c.get('document_latest') or c.get('document_baseline') if c else b['source'] if b else e['source'] if e else p.get('source'),
                        'provider_source':e['provider_source'] if e else None,
                        'asset_bucket':asset_bucket,
                        'effective_from':o.get('effective_from') if o else None,'historical_validity':'requires_point_in_time_review',
                        'provider_category':o['index_metadata'].get('indexClassifyEn') if o else None,
                        'provisional_sector':category,'sector_status':'official_weight_fractional_exposure' if sw else 'not_assigned',
                        'primary_industry_method':'fractional_weighted_exposure_no_dominance_threshold',
                        'theme_name':o['index_name'] if o and o['index_metadata'].get('indexClassifyEn')=='Thematic' else None,
                        'index_candidates':choices,'mapping_conflict':conflict,
                        'verification_status':'pending' if conflict else 'not_applicable' if no_index else 'verified' if o or b or e or (c and c['evidence_tier'] in ('issuer_code_since_listing','issuer_code_both_endpoints','official_provider_product_list')) else 'pending' if index or (p.get('tracking_name') and '无跟踪' not in p['tracking_name']) else 'unmatched',
                        'fund_type':p.get('fund_type'),'lifecycle_status':fund.get('lifecycle_status','active'),
                        'relation_note':'多来源指数代码冲突，需核实有效期；不重复计入' if conflict else '增强ETF业绩比较基准已核实，不代表被动复制；实际行业需按持仓核实，不自动并入被动指数资金汇总' if enhanced else '披露为无跟踪标的／货币类，不适用指数归并；行业需另按资产或持仓核查' if no_index else '指数提供方目录与发行人标的名称双重核实；币种及收益变体、行情序列与历史有效期另审，不强制归入申万行业' if e else '历史生效期仍需逐日期核验；当前表不承诺整年映射有效',
                        'sw_membership_join':{'dominant_sector':sw['dominant_sector'],'sector_weights_pct':sw['sector_weights_pct'],
                            'unknown_weight_pct':sw['unknown_weight_pct'],'weight_dates':sw['weight_dates'],
                            'status':'official_inputs_fractional_exposure_current_snapshot','dominant_sector_is_legacy_tag_only':True} if sw else None})
    from event_rules import confirmed_events,mapping_at
    from fund_status import delist_dates,lifecycle
    events=confirmed_events();delisted=delist_dates();day=read('rolling-radar-5d.json')['snapshots'][-1]['as_of']
    registry_path=ROOT/'critical-event-registry.json'
    all_events=read(registry_path.name)['events'] if registry_path.exists() else []
    funds_by_code={f['code']:f for f in read('universe.json')['universe']}
    for row in records:
        code=row['etf_code'];timeline=[e for e in events if e['etf_code']==code and e['kind']=='tracking_index_change']
        if row['verification_status']=='pending' and not row.get('pending_review'):
            row['pending_review']={'reason_zh':'已获得基金资料或候选标的，正式指数代码、提供方及生效日期仍需证据核实；不凭简称归并。','issuer_tracking_name_found':row.get('index_name'),'last_shares_date':funds_by_code.get(code,{}).get('last_seen_in_daily_shares')}
        if timeline:
            current=mapping_at(code,day,{'index_code':row['index_code'],'provider':(row.get('index_identity') or {}).get('provider'),'index_name':row.get('index_name')},timeline)
            row.update(index_code=current['index_code'],index_name=current['index_name'],index_identity=index_identity(current['index_code'],current['provider']))
            row['dated_tracking_events']=[{'effective_date':e['effective_date'],'before_index':e['before_index'],'after_index':e['after_index'],'source':e['source']} for e in timeline]
        row['lifecycle_status']=lifecycle(code,day)
        row['critical_event_review_count']=sum(e['etf_code']==code and e['status']=='needs_review' for e in all_events)
    from review_overrides import merge_ledger
    merge_ledger(records,day)
    out={'records':records,'count':len(records),'mapped_index_count':sum(bool(r['index_code']) for r in records),
         'note':'Index identity and SW industry classification are distinct evidence claims. Provider Thematic indices retain their exact index names; no invented broad theme merges.'}
    out['status_counts']=dict(Counter(r['verification_status'] for r in records))
    (ROOT/'etf-index-sector-ledger.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    (ROOT.parent/'data/generated/etf-index-sector-ledger.js').write_text('window.ETF_MAPPING_LEDGER='+json.dumps(out,ensure_ascii=False,separators=(',',':'))+';',encoding='utf8')
    print(json.dumps({k:v for k,v in out.items() if k not in ('records','note')}))
if __name__=='__main__':main()
