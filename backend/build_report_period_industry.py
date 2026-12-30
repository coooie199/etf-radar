"""Report-period holdings snapshots, without carrying weights to other dates.

These retrospectively disclosed end-of-period holdings proxy a five-day flow
window. They are neither daily historical holdings nor as-known-at-the-time PIT.
"""
import hashlib,json,re
from collections import defaultdict
from decimal import Decimal as D
from pathlib import Path
from build_sector_crossborder import SW31_LABELS
from build_sw_exposure import stock_name
from build_stock_identity_evidence import identity_name
ROOT=Path(__file__).resolve().parent

def main():
    read=lambda p:json.loads(p.read_text(encoding='utf8'))
    plan=read(ROOT/'historical-holdings/report-plan.json');stock_names=read(ROOT/'industry-exposure/stock-sw31.json')['stocks']
    alias_path=ROOT/'stock-identity-evidence.json'
    aliases=read(alias_path)['stocks'] if alias_path.exists() else {}
    pit=defaultdict(list)
    for row in read(ROOT/'sw-industry-pit-intervals.json')['records']:pit[row['stock_code']].append(row)
    etfs={s['as_of']:s for s in read(ROOT/'rolling-etf-flows.json')['snapshots']}
    radar={s['as_of']:s for s in read(ROOT/'rolling-radar-5d.json')['snapshots']}
    accepted=[];errors=[]
    for item in plan['records']:
        try:
            doc=item['document'];path=ROOT/'announcement-evidence/documents'/(doc['ID']+'.txt')
            text=path.read_text(encoding='utf8');economic=item['economic_date'];year,month,day=economic.split('-')
            compact=re.sub(r'\s+','',text)
            if not any(v in compact for v in [economic,f'{year}年{int(month)}月{int(day)}日',f'{year}年{month}月{day}日']):raise ValueError('Economic report date not confirmed in body')
            title=re.sub(r'\s+','',doc['TITLE']);code=item['etf_code']
            if not (code in compact or doc.get('FUNDCODE')==code and title[:20] in compact[:2000]):raise ValueError('Fund identity not confirmed')
            equity=list(re.finditer(r'\n[ \t]*[578]\.4(?!\.)[^\n]*权益投资明细',text))
            if equity:
                foreign_block=text[equity[-1].end():]
                boundary=re.search(r'\n[ \t]*[578]\.5(?!\.)',foreign_block)
                if boundary:foreign_block=foreign_block[:boundary.start()]
                if len(re.findall(r'\bHK\b',foreign_block))>=3 and not re.search(r'^[ \t]*\d{1,4}[ \t]+\d{6}[ \t]+',foreign_block,re.M):
                    raise ValueError('non_mainland_holdings_only; kept outside SW31, not parser failure')
            starts=[m for m in re.finditer(r'\n\s*([578])\.3(?!\.)[ \t]*[^\n]*股票投资明细',text) if '..' not in text[m.end():m.end()+30]]
            if starts:
                start=starts[-1];section_start=start.end()
                end=re.search(r'\n\s*'+start[1]+r'\.4(?:\s|报告|期末)',text[section_start:])
            else:
                fallback=[m for m in re.finditer(r'\n[ \t\f]*(?:报告)?期末按公允价值占基金资产净值比例大小排序的(?:所有|前十名)?股票投资明细',text) if '..' not in text[m.end():m.end()+30]]
                if not fallback:raise ValueError('Holdings section missing')
                section_start=fallback[-1].end()
                end=None
            if not end:
                # Some managers omit section numbers; stop at the next major
                # asset section, never at a stock sub-table or page heading.
                end=re.search(r'\n[ \t\f]*(?:[578]\.4[ \t]*)?(?:报告期内股票投资组合的重大变动|报告期末按债券品种分类的债券投资组合)',text[section_start:])
            if not end:raise ValueError('Holdings section boundary missing')
            block=text[section_start:section_start+end.start()].replace('\f','\n')
            matches=list(re.finditer(r'^[ \t]*(\d{1,4})[ \t]+(\d{6})[ \t]+(.+?)[ \t]+([\d,]+(?:\.\d+)?)[ \t]+(?:([\d,]+\.\d{0,2})[ \t]+)?(\d+\.\d{2})[ \t]*$',block,re.M))
            rows=[]
            for m in matches:
                values=list(m.groups())
                if values[4] is None:
                    before=block[:m.start()].rstrip().splitlines()[-1:]
                    after=block[m.end():].lstrip().splitlines()[:1]
                    if re.fullmatch(r'[\d,]+',values[2]) and re.fullmatch(r'[\d,]+\.\d{2}',values[3]) and after and re.fullmatch(r'[\u4e00-\u9fffA-Za-z*ＳＴ\s]+',after[0]):
                        # Name moved to the next line; quantity and value are
                        # both present on the security-code line.
                        values[2],values[3],values[4]=after[0].strip(),values[2],values[3]
                    elif re.fullmatch(r'[\d,]+\.\d{2}',values[3]) and before and after and re.fullmatch(r'\s*[\d,]+\s*',before[0]) and re.fullmatch(r'\s*\d{1,2}\s*',after[0]):
                        # Quantity straddles the code line; do not mistake the
                        # market value remaining on that line for quantity.
                        values[3],values[4]=before[0].strip()+after[0].strip(),values[3]
                    elif before and after and re.fullmatch(r'\s*[\d,]+\s*',before[0]) and re.fullmatch(r'\s*\.\d{2}\s*',after[0]):
                        values[4]=before[0].strip()+after[0].strip()
                    elif not before or not after or not re.fullmatch(r'\s*[\d,]+\.\d?\s*',before[0]) or not re.fullmatch(r'\s*\d{1,2}\s*',after[0]):
                        # Flow allocation uses the explicitly printed final NAV
                        # percentage, not quantity or market value. Preserve an
                        # unresolved wrapped currency field as NULL, never infer
                        # it, while keeping independently validated weights.
                        values[4]=None
                elif len(values[4].split('.')[-1])<2:
                    needed=2-len(values[4].split('.')[-1])
                    remainder=block[m.end():m.end()+700]
                    next_stock=re.search(r'^[ \t]*\d{1,4}[ \t]+\d{6}[ \t]+',remainder,re.M)
                    if next_stock:remainder=remainder[:next_stock.start()]
                    candidates=re.findall(r'^[ \t]*(\d{'+str(needed)+r'})[ \t]*$',remainder,re.M)
                    if len(candidates)==1:values[4]+=candidates[0]
                    else:values[4]=None  # Weight is explicit; money is not used in allocation.
                if D(values[5])>100:raise ValueError('Column mismatch: percentage outside range')
                rows.append(values)
            expected=len(re.findall(r'^[ \t]*\d{1,4}[ \t]+\d{6}[ \t]+',block,re.M))
            # Recover double-wrapped quantity/value only when code, name and
            # final percentage are printed unambiguously on the same row.
            seen_rows={(r[0],r[1]) for r in rows}
            for m in re.finditer(r'^[ \t]*(\d{1,4})[ \t]+(\d{6})[ \t]+([^\d\n]+?)[ \t]+([\d,]+)[ \t]+([\d,]+\.\d{0,2})[ \t]+(\d+\.\d{2})[ \t]*$',block,re.M):
                rank,stock,name,quantity,mv,pct=m.groups()
                if (rank,stock) not in seen_rows:
                    rows.append([rank,stock,name,quantity,None,pct]);seen_rows.add((rank,stock))
            for m in re.finditer(r'^[ \t]*(\d{1,4})[ \t]+(\d{6})[ \t]+(.+?)[ \t]+(\d+\.\d{2})[ \t]*$',block,re.M):
                rank,stock,body,pct=m.groups()
                if (rank,stock) in seen_rows:continue
                name=re.split(r'[ \t]+(?=[\d,])',body,maxsplit=1)[0].strip()
                if not re.search(r'[\u4e00-\u9fff]',name):continue
                # Explicit code/name/final percentage suffice for allocation.
                # Ambiguous wrapped quantity and currency remain NULL.
                rows.append([rank,stock,name,None,None,pct]);seen_rows.add((rank,stock))
            foreign_rows=list(re.finditer(r'^[ \t]*\d{1,4}[ \t]+\d{4,5}[ \t]+[^\n]*?[ \t](\d+\.\d{2})[ \t]*$',block,re.M))
            foreign_count=len(re.findall(r'^[ \t]*\d{1,4}[ \t]+\d{4,5}[ \t]+',block,re.M))
            if not rows and not expected and foreign_count:
                raise ValueError('non_mainland_holdings_only; kept outside SW31, not parser failure')
            if not rows or len(rows)!=expected:raise ValueError(f'Wrapped/incomplete row extraction {len(rows)}/{expected}')
            if len({r[1] for r in rows})!=len(rows):raise ValueError('Duplicate stock identity needs manual review')
            total=sum((D(r[-1]) for r in rows),D(0))
            if not 0<=total<=D('100.5'):raise ValueError('Reported net-asset percentage sum invalid')
            accounting=None
            if total>100:
                stock_value=re.search(r'其中[：:]股票投资\s+([\d,]+\.\d{2})',text)
                net_assets=re.search(r'(?:净资产合计|所有者权益合计)\s+([\d,]+\.\d{2})',text)
                if not stock_value or not net_assets:raise ValueError('Above-100 NAV weights require balance-sheet evidence')
                value=D(stock_value[1].replace(',',''));net=D(net_assets[1].replace(',',''))
                if net<=0 or abs(value/net*100-total)>D(len(rows))*D('.005')+D('.01'):
                    raise ValueError('Above-100 NAV weights do not reconcile to stock value/net assets')
                accounting={'stock_investment_value_cny':str(value),'net_assets_cny':str(net),
                            'exact_stock_to_nav_pct':str(value/net*100),'rounded_row_sum_pct':str(total),
                            'reason':'stock value exceeds net assets; signed other net assets' if value>net else 'sum of individually rounded percentages; signed rounding residual'}
            weights=defaultdict(lambda:D(0));constituents=[]
            for rank,stock,name,quantity,mv,pct in rows:
                assignments=[r for r in pit[stock] if r['in_date']<=economic and (r['out_date'] is None or economic<r['out_date'])]
                current_match=stock in stock_names and identity_name(name)==identity_name(stock_names[stock]['stock_name'])
                alias=aliases.get(stock,{}).get(identity_name(name))
                name_match=current_match or alias is not None
                sector=assignments[0]['sector'] if len(assignments)==1 and name_match else None
                if sector:weights[sector]+=D(pct)
                constituents.append({'stock_code':stock,'stock_name':name,'net_asset_weight_pct':pct,'market_value_cny':mv.replace(',','') if mv else None,'market_value_wrapped_not_used':mv is None,
                                     'sector':sector,'sector_effective_date':economic,'identity_name_confirmed':name_match,
                                     'identity_evidence':{'kind':'SW_security_name'} if current_match else alias})
            accepted.append({'etf_code':code,'economic_date':economic,'published_date':doc['PUBLISHDATE'][:10],
                'source':f'https://pdf.dfcfw.com/pdf/H2_{doc["ID"]}_1.pdf','document_id':doc['ID'],
                'document_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'coverage_kind':item['coverage_kind'],
                'reported_stock_weight_pct':str(total),'identified_sector_weight_pct':str(sum(weights.values(),D(0))),
                'foreign_holding_rows':foreign_count,'foreign_weight_rows_parsed':len(foreign_rows),
                'reported_foreign_weight_pct':str(sum((D(m[1]) for m in foreign_rows),D(0))),
                'above_100_nav_accounting':accounting,
                'sector_weights_pct':{k:str(v) for k,v in weights.items()},'constituents':constituents,
                'as_known_at_economic_date':False,'weight_units':'percent_of_fund_net_assets'})
        except Exception as error:errors.append({'etf_code':item['etf_code'],'economic_date':item['economic_date'],'document_id':item['document']['ID'],'error':str(error)})
    snapshots=[]
    for economic in sorted({r['economic_date'] for r in accepted}):
        if economic not in etfs or economic not in radar:continue
        flows={r[0]:r for r in etfs[economic]['rows']};sector={s:{'flow':D(0),'base':D(0),'end':D(0),'codes':set()} for s in SW31_LABELS}
        details=[];input_flow=D(0);input_base=D(0);input_end=D(0);unknown=D(0);unknown_base=D(0);used=set();missing=[]
        for r in [a for a in accepted if a['economic_date']==economic]:
            code=r['etf_code'];f=flows.get(code)
            if f is None:missing.append(code);continue
            if code in used:raise ValueError('Duplicate report/fund snapshot')
            used.add(code);amount,base,end=map(lambda v:D(str(v)),f[1:4]);input_flow+=amount;input_base+=base;input_end+=end;allocated=D(0)
            for label,pct in r['sector_weights_pct'].items():
                w=D(pct)/100;sector[label]['flow']+=amount*w;sector[label]['base']+=base*w;sector[label]['end']+=end*w
                if w>0:sector[label]['codes'].add(code)
                allocated+=w
            unknown+=amount*(1-allocated);unknown_base+=base*(1-allocated)
            details.append({k:v for k,v in r.items() if k!='constituents'})
        rows=[{'label':label,'flow_cny':str(v['flow']) if v['codes'] else None,'baseline_aum_cny':str(v['base']) if v['codes'] else None,
               'end_aum_cny':str(v['end']) if v['codes'] else None,'flow_ratio_pct':str(v['flow']/v['base']*100) if v['base']>0 else None,
               'etf_count':len(v['codes']),'index_count':None,'status':'report_period_holdings_retrospective_proxy'} for label,v in sector.items()]
        error=input_flow-sum((v['flow'] for v in sector.values()),D(0))-unknown
        if abs(error)>D('.01'):raise ValueError('Historical sample allocation not conserved')
        snapshots.append({'as_of':economic,'baseline_date':radar[economic]['baseline_date'],'dates':radar[economic]['dates'],
            'sector_rows':rows,'input_total':{'flow_cny':str(input_flow),'baseline_aum_cny':str(input_base),'etf_count':len(used),'index_count':None},
            'unknown_classification':{'label':'未披露／未识别股票及非股票净资产、报告尾差','flow_cny':str(unknown),'etf_count':len(used),'index_count':None},
            'missing_weight_files':{'label':'未纳入本批报告的其他ETF','flow_cny':None,'etf_count':None,'index_count':None},
            'weight_rounding':{'label':'报告权重尾差已含于未分配项','flow_cny':None,'etf_count':None,'index_count':None},
            'missing_etf_inputs':missing,'index_details':[],'fund_report_details':details,'conservation_error_cny':str(error),
            'is_report_period_snapshot':True,'no_interpolation_or_forward_fill':True,'as_known_at_economic_date':False})
    out={'snapshots':snapshots,'holdings_records':accepted,'errors':errors,'collection_errors':plan['errors'],
        'method':'report_period_end_actual_fund_holdings_times_five_day_flow_retrospective_estimate',
        'not_daily_historical_weights':True,'no_current_holdings_backfill':True,
        'limitation':'Reports are published after their economic dates. Points use end-of-period weights as a five-day proxy, not weights on every flow day. Quarterly top-ten holdings remain partial; undisclosed assets are unknown.'}
    (ROOT/'historical-report-industry.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    public={k:v for k,v in out.items() if k!='holdings_records'}
    (ROOT.parent/'data/generated/historical-report-industry.js').write_text('window.HISTORICAL_REPORT_INDUSTRY='+json.dumps(public,ensure_ascii=False,separators=(',',':'))+';',encoding='utf8')
    print(json.dumps({'accepted_reports':len(accepted),'holdings_rows':sum(len(r['constituents']) for r in accepted),'period_points':len(snapshots),'errors':len(errors)}))

if __name__=='__main__':main()
