"""Join official SW stock membership and CSI weights; never normalize unknowns away."""
import json,time,re,unicodedata
from pathlib import Path
from datetime import datetime,timezone
from collections import defaultdict
from decimal import Decimal
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'industry-exposure';OUT.mkdir(exist_ok=True)
def save(p,data):p.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
def cache_current(path,observed):
    return path.exists() and json.loads(path.read_text(encoding='utf8')).get('observed_at','')[:10]==observed[:10]
def stock_name(value):
    return re.sub(r'^(?:\*?ST|XD|XR|DR)','',re.sub(r'\s+','',unicodedata.normalize('NFKC',str(value))).upper())
def main():
    import akshare as ak
    observed=datetime.now(timezone.utc).isoformat()
    catalog=ak.index_realtime_sw(symbol='一级行业')
    if len(catalog)!=31:raise ValueError('Expected 31 official SW first-level indices')
    stocks={};conflicts=[];errors=[]
    for _,r in catalog.iterrows():
        code=str(r['指数代码']).split('.')[0];name=r['指数名称'];path=OUT/f'sw-{code}.json'
        if cache_current(path,observed):rows=json.loads(path.read_text(encoding='utf8'))['rows']
        else:
            frame=ak.index_component_sw(symbol=code);rows=json.loads(frame.to_json(orient='records',date_format='iso',force_ascii=False))
            save(path,{'source':f'https://www.swsresearch.com/institute-sw/api/index_publish/details/component_stocks/?swindexcode={code}',
                       'observed_at':observed,'sector':name,'rows':rows})
            time.sleep(.2)
        for row in rows:
            stock=str(row['证券代码']).split('.')[0].zfill(6)
            if stock in stocks and stocks[stock]['sector']!=name:conflicts.append(stock);continue
            stocks[stock]={'sector':name,'stock_name':row.get('证券名称'),'sw_index_code':code,'beginning_date':row.get('计入日期')}
    if conflicts:raise ValueError('Conflicting SW stock sectors: '+str(conflicts[:10]))
    save(OUT/'stock-sw31.json',{'observed_at':observed,'stocks':stocks,'sector_count':31})
    pit_path=ROOT/'sw-industry-pit-intervals.json'
    pit=defaultdict(list)
    if pit_path.exists():
        for record in json.loads(pit_path.read_text(encoding='utf8'))['records']:pit[record['stock_code']].append(record)
    mappings=json.loads((ROOT/'official-mappings.json').read_text(encoding='utf8'))['records']
    targets={r['official_index_code']:r for r in mappings if r['product'].get('assetClassEn')=='Equity'
             and r['index_metadata'].get('regionEn')=='China Mainland'}
    for row in json.loads((ROOT/'cni-reviewed-candidates.json').read_text(encoding='utf8'))['records']:
        name=row['tracking_name']
        if any(word in name for word in ('港股','香港','海外')):continue
        targets.setdefault(row['index_code'],{'index_name':name,'_provider':'CNI','index_metadata':{'indexClassifyEn':'CNI'}})
    result=[]
    for n,(code,meta) in enumerate(sorted(targets.items()),1):
        try:
            provider=meta.get('_provider','CSI')
            path=OUT/f'{provider.lower()}-{code}.json'
            if cache_current(path,observed):rows=json.loads(path.read_text(encoding='utf8'))['rows']
            else:
                frame=ak.index_detail_cni(symbol=code) if provider=='CNI' else ak.index_stock_cons_weight_csindex(symbol=code)
                if provider=='CNI':frame=frame.rename(columns={'样本代码':'成分券代码'})
                if frame.empty:raise ValueError('empty official weight file')
                rows=json.loads(frame.to_json(orient='records',date_format='iso',force_ascii=False))
                source=f'https://www.cnindex.com.cn/module/index-detail.html?act_menu=1&indexCode={code}' if provider=='CNI' else f'https://oss-ch.csindex.com.cn/static/html/csindex/public/uploads/file/autofile/closeweight/{code}closeweight.xls'
                save(path,{'source':source,
                           'observed_at':observed,'rows':rows})
                time.sleep(.3)
            weights=defaultdict(float);total=0;unknown=0;seen=set();dates=set();name_mismatches=[];code_names=defaultdict(set)
            for row in rows:
                stock=str(row['成分券代码']).split('.')[0].zfill(6);weight=float(row['权重'])
                name=row.get('成分券名称') or row.get('样本简称')
                identity=(stock,stock_name(name))
                if identity in seen or weight<0:raise ValueError('duplicate constituent identity or negative weight')
                seen.add(identity);code_names[stock].add(stock_name(name));total+=weight;dates.add(str(row['日期'])[:10])
                if stock in stocks and stock_name(name)==stock_name(stocks[stock]['stock_name']):
                    effective_day=str(row['日期'])[:10]
                    assignments=[r for r in pit[stock] if r['in_date']<=effective_day and (r['out_date'] is None or effective_day<r['out_date'])]
                    if pit_path.exists():
                        if len(assignments)==1 and assignments[0]['sector']:weights[assignments[0]['sector']]+=weight
                        else:unknown+=weight
                    else:weights[stocks[stock]['sector']]+=weight
                else:
                    unknown+=weight
                    if stock in stocks:name_mismatches.append({'code':stock,'weight_name':name,'sw_name':stocks[stock]['stock_name']})
            if not 98<=total<=102:raise ValueError(f'weight sum {total} outside 98-102%')
            top=max(weights,key=weights.get) if weights else None
            dominant=top if top and weights[top]>=60 and total-unknown>=90 else None
            result.append({'provider':provider,'index_code':code,'index_name':meta['index_name'],'weight_dates':sorted(dates),
                           'source_class':meta['index_metadata'].get('indexClassifyEn'),
                           'industry_membership_basis':'official_effective_intervals_at_weight_date' if pit_path.exists() else 'current_membership',
                           'sector_weights_pct':dict(weights),'total_weight_pct':total,'unknown_weight_pct':unknown,
                           'name_mismatches':name_mismatches,
                           'ambiguous_code_names':{code:sorted(names) for code,names in code_names.items() if len(names)>1},
                           'dominant_sector':dominant,'classification':'single_sector_60pct' if dominant else 'multi_sector_or_unknown',
                           'constituents':len(rows),'evidence':f'official_{provider.lower()}_weights_join_official_sw_membership',
                           'historical_usage':'current_observed_snapshot_only_not_full_year_backfill'})
        except Exception as error:errors.append({'index_code':code,'error':str(error)[:200]})
        if n%20==0:print('SW exposure',n,'/',len(targets),'ok',len(result),'errors',len(errors),flush=True)
        if n%20==0:save(OUT/'progress.json',{'records':result,'errors':errors})
    output={'observed_at':observed,'sector_count':31,'stock_count':len(stocks),'records':result,'errors':errors,
            'note':'Official SW stock classification joined to official CSI weights. 60% dominant-sector rule is a project rule, not a provider-issued ETF sector classification. Unknown weight is not rescaled. Snapshot cannot be used as historical point-in-time weights.'}
    latest=json.loads((ROOT/'rolling-radar-5d.json').read_text(encoding='utf8'))['snapshots'][-1]
    groups={g['index_code']:g for g in latest['groups'] if g['complete']}
    allocations=defaultdict(lambda:Decimal(0));included=[];unallocated=Decimal(0);flow_sum=Decimal(0)
    for row in result:
        group=groups.get(row['index_code'])
        if not group or any(day>latest['as_of'] for day in row['weight_dates']):continue
        if group['index_class'] not in ('Sector','Thematic') and not (row['provider']=='CNI' and (row['dominant_sector'] or '主题' in row['index_name'])):continue
        flow=Decimal(str(group['net_flow_cny']));allocated=Decimal(0)
        for sector,weight in row['sector_weights_pct'].items():
            amount=flow*Decimal(str(weight))/100;allocations[sector]+=amount;allocated+=amount
        unallocated+=flow-allocated;flow_sum+=flow;included.append(row['index_code'])
    output['legacy_current_exposure_estimate_not_primary']=True
    output['primary_exposure_artifact']='weighted-industry-exposure.json'
    output['current_exposure_estimate']={'as_of':latest['as_of'],'method':'legacy_partial_scope_snapshot_estimate_not_primary_display',
        'index_codes':included,'input_flow_cny':str(flow_sum),'unallocated_and_rounding_cny':str(unallocated),
        'sector_flow_cny':{sector:str(value) for sector,value in allocations.items()},
        'conservation_error_cny':str(flow_sum-sum(allocations.values(),Decimal(0))-unallocated)}
    save(ROOT/'sw-industry-exposure.json',output)
    (ROOT.parent/'data/generated/sw-industry-exposure.js').write_text('window.SW_EXPOSURE='+json.dumps(output,ensure_ascii=False,separators=(',',':'))+';',encoding='utf8')
    print(json.dumps({'stocks':len(stocks),'indices':len(result),'errors':len(errors),'dominant':sum(bool(r['dominant_sector']) for r in result)}))
if __name__=='__main__':main()
