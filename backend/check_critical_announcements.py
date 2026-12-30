"""Turn announcement evidence into dated events or explicit review candidates.

Title/date guesses never change a split factor or a tracking relationship.
"""
import hashlib,json,re
from concurrent.futures import ThreadPoolExecutor,as_completed
from datetime import date,datetime,timezone
from decimal import Decimal as D
from pathlib import Path
from collect_split_documents import one as download
from collect_announcement_delta import seed,CRITICAL
ROOT=Path(__file__).resolve().parent
DATE=r'(\d{4})[年/-](\d{1,2})[月/-](\d{1,2})日?'
def effective_dates(text,kind):
    patterns={
        'delisting':[r'自'+DATE+r'起?(?:终止|停止)上市',r'终止上市(?:交易)?(?:日期|日)(?:为|是|：|:)?'+DATE],
        'share_conversion':[r'(?:基金份额)?(?:折算|拆分|合并)(?:基准日|日)(?:期)?(?:为|是|：|:)?'+DATE],
        'tracking_index_change':[r'自'+DATE+r'起.{0,60}?(?:变更|更换|调整).{0,12}(?:标的|跟踪)指数',r'(?:变更|调整)(?:生效日|生效日期)(?:为|是|：|:)?'+DATE],
        'cash_dividend':[r'除息日(?:期)?(?:为|是|：|:)?'+DATE],
        'subscription_status':[r'自'+DATE+r'起.{0,25}(?:暂停|恢复)'],
        'index_methodology_change':[]}.get(kind,[])
    if kind=='last_operation_date':patterns=[r'最后运作日[（(：:]?'+DATE]
    result=set()
    for pattern in patterns:
        for match in re.finditer(pattern,text):
            try:result.add(date(*map(int,match.groups()[:3])).isoformat())
            except ValueError:pass
    return sorted(result)
def classify(title):
    if any(k in title for k in ('终止上市','终止交易')):return 'delisting'
    if '清算' in title:return 'last_operation_date'
    if any(k in title for k in ('折算','拆分','合并份额')):return 'share_conversion'
    if any(k in title for k in ('变更标的指数','变更跟踪指数','更换标的指数','调整标的指数')):return 'tracking_index_change'
    if any(k in title for k in ('指数编制方案','指数更名','变更基金名称')):return 'index_methodology_change'
    if any(k in title for k in ('分红','收益分配')):return 'cash_dividend'
    return 'subscription_status'
def extract(item,text,known_codes):
    doc=item['document'];code=item['etf_code'];compact=re.sub(r'\s+','',text);kind=classify(doc['TITLE'])
    dates=effective_dates(compact,kind);codes={c for c in known_codes if re.search(r'(?<!\d)'+re.escape(c)+r'(?!\d)',compact)}
    out={'event_id':code+':'+doc['ID'],'etf_code':code,'kind':kind,'status':'needs_review',
        'effective_date':dates[0] if len(dates)==1 else None,'candidate_effective_dates':dates,
        'published_date':doc['PUBLISHDATE'][:10],'title':doc['TITLE'],'document_id':doc['ID'],
        'source':'https://pdf.dfcfw.com/pdf/H2_'+doc['ID']+'_1.pdf',
        'text_sha256':hashlib.sha256(text.encode()).hexdigest(),
        'unique_etf_identity_confirmed':codes=={code},
        'review_reason':'Requires unambiguous ETF identity, effective date and event-specific fields'}
    if codes!={code} or len(dates)!=1:
        out['review_reason']='Multiple/missing ETF identities or effective dates; no automatic input replacement';return out
    if kind=='delisting' and '终止上市' in compact and not any(k in doc['TITLE'] for k in ('可能','风险','提示性')):
        out.update(status='confirmed',review_reason='Issuer PDF: exact ETF code and explicit termination date')
    elif kind=='share_conversion':
        factors=set(re.findall(r'每(?:1|一)份(?:原)?基金份额(?:将)?(?:折算|拆分|合并)为([\d.]+)份',compact))
        if len(factors)==1 and D(next(iter(factors))).is_finite() and D(next(iter(factors)))>0:
            out.update(status='confirmed',shares_per_old_share=str(D(next(iter(factors)))),review_reason='Explicit old-to-new shares per one old share; not an observed share jump')
    elif kind=='tracking_index_change':
        before=re.search(r'原标的指数代码(?:为|：|:)?([A-Z0-9]{6})\.(CSI|CNI)',compact)
        after=re.search(r'(?:新|变更后)标的指数代码(?:为|：|:)?([A-Z0-9]{6})\.(CSI|CNI)',compact)
        if before and after and before.groups()!=after.groups():
            out.update(status='confirmed',before_index={'index_code':before[1],'provider':before[2],'index_name':before[1]},
                       after_index={'index_code':after[1],'provider':after[2],'index_name':after[1]},review_reason='Explicit old/new provider-qualified index codes and effective date')
    elif kind in ('cash_dividend','subscription_status','last_operation_date'):
        out.update(status='confirmed',review_reason='Explicit dated operational event; never substitute NAV or count pause as zero flow')
    return out
def main():
    read=lambda n:json.loads((ROOT/n).read_text(encoding='utf8'))
    delta=read('announcement-delta.json');known={r['code'] for r in read('universe.json')['universe']}
    pending_path=ROOT/'nav-pending-audit.json'
    candidates={(i['etf_code'],i['document']['ID']):i for i in delta['critical_candidates']}
    if pending_path.exists():
        for row in read(pending_path.name)['records']:
            if row['status']!='nav_missing_requires_review':continue
            for doc in seed(row['code']):
                if any(term in doc['TITLE'] for term in CRITICAL):
                    candidates[(row['code'],doc['ID'])]={'etf_code':row['code'],'document':doc,'trigger':'stale_NAV_targeted_archive_check'}
    delta['critical_candidates']=list(candidates.values())
    docs={i['document']['ID']:i['document'] for i in delta['critical_candidates']};failures={}
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs={pool.submit(download,doc):key for key,doc in docs.items()}
        for job in as_completed(jobs):
            try:job.result()
            except Exception as error:failures[jobs[job]]=str(error)[:200]
    old=read('critical-event-registry.json')['events'] if (ROOT/'critical-event-registry.json').exists() else []
    events={e['event_id']:e for e in old}
    for item in delta['critical_candidates']:
        key=item['document']['ID'];code=item['etf_code']
        if key in failures:
            events[code+':'+key]={'event_id':code+':'+key,'etf_code':code,'kind':classify(item['document']['TITLE']),
                'status':'needs_review','effective_date':None,'document_id':key,'title':item['document']['TITLE'],
                'source':'https://pdf.dfcfw.com/pdf/H2_'+key+'_1.pdf','review_reason':'Document retrieval failed: '+failures[key]};continue
        text=(ROOT/'announcement-evidence/documents'/(key+'.txt')).read_text(encoding='utf8')
        row=extract(item,text,known);row['pdf_sha256']=hashlib.sha256((ROOT/'announcement-evidence/documents'/(key+'.pdf')).read_bytes()).hexdigest()
        previous=events.get(row['event_id'])
        if previous and previous['status']=='confirmed' and (previous.get('pdf_sha256')!=row['pdf_sha256'] or any(previous.get(k)!=row.get(k) for k in ('kind','effective_date','shares_per_old_share','before_index','after_index'))):
            row.update(status='needs_review',review_reason='Previously confirmed source or effective fields changed; review required')
        events[row['event_id']]=row
    out={'checked_at_utc':datetime.now(timezone.utc).isoformat(),'announcement_scan':{k:delta[k] for k in ('start','end','requested_codes','checked_codes','result')},
         'events':list(events.values()),'retrieval_errors':failures,'policy':'Only confirmed, dated events affect calculations; no publication-date substitution; no historical holdings backfill'}
    (ROOT/'critical-event-registry.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    print({'candidate_documents':len(docs),'event_records':len(events),'confirmed':sum(e['status']=='confirmed' for e in events.values()),'retrieval_errors':len(failures)})
if __name__=='__main__':main()
