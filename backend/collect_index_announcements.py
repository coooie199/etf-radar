"""Public CSI announcement search and CNI published notice links, with evidence.

Publisher announcements are review inputs, never invented daily weights.
"""
import hashlib,json,re,subprocess
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
from urllib.parse import urlencode,urljoin
import requests
from bs4 import BeautifulSoup
ROOT=Path(__file__).resolve().parent
def main():
    end=date.today().isoformat();start=(date.today()-timedelta(days=14)).isoformat()
    folder=ROOT/'announcement-evidence/index-publishers'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ');folder.mkdir(parents=True)
    records=[];errors=[];sources=[]
    ledger=json.loads((ROOT/'etf-index-sector-ledger.json').read_text(encoding='utf8'))
    known={provider:{r['index_code'] for r in ledger['records'] if (r.get('index_identity') or {}).get('provider')==provider} for provider in ('CSI','CNI')}
    session=requests.Session();session.headers.update({'User-Agent':'Mozilla/5.0'})
    def fetch(url,name):
        r=session.get(url,timeout=25);r.raise_for_status();path=folder/name;path.write_bytes(r.content)
        sources.append({'url':url,'file':str(path.relative_to(ROOT)),'sha256':hashlib.sha256(r.content).hexdigest()});return r.content
    try:
        for page in range(1,21):
            url='https://www.csindex.com.cn/csindex-home/search/search-content?'+urlencode({'lang':'cn','searchInput':'指数','pageNum':page,'pageSize':50,'sortField':'date','dateRange':'all','contentType':'announcement'})
            payload=json.loads(fetch(url,f'csi-page-{page}.json'));batch=payload.get('data')
            if not isinstance(batch,list):raise ValueError('CSI search schema changed')
            for r in batch:
                day=r.get('itemDate','')[:10]
                if not start<=day<=end:continue
                detail='https://www.csindex.com.cn/csindex-home/announcement/queryAnnouncementById?id='+str(r['id'])
                entry={'provider':'CSI','id':str(r['id']),'title':BeautifulSoup(r.get('headline',''),'html.parser').get_text(),
                       'published_date':day,'source':detail,'status':'publisher_notice_needs_effective_date_review'}
                try:
                    raw=fetch(detail,f'csi-{r["id"]}-detail.json');body=json.loads(raw)
                    if str(body.get('code'))!='200' or not isinstance(body.get('data'),dict) or not body['data'].get('content'):raise ValueError('CSI announcement detail schema missing content')
                    entry['detail_file']=sources[-1]['file']
                    entry['index_codes_explicit_in_document']=sorted(set(re.findall(r'(?<![A-Z0-9])(?:\d{6}|H\d{5})(?![A-Z0-9])',json.dumps(body,ensure_ascii=False))))
                    entry['tracked_index_code_candidates']=sorted(set(entry['index_codes_explicit_in_document'])&known['CSI'])
                except Exception as error:entry['detail_error']=str(error)
                records.append(entry)
            if not batch or min(r.get('itemDate','9999') for r in batch)<start:break
        else:errors.append({'provider':'CSI','error':'pagination limit reached; recent coverage not proven'})
    except Exception as error:errors.append({'provider':'CSI','error':str(error)})
    try:
        url='https://www.cnindex.com.cn/zh_information/notices_news/'
        raw=fetch(url,'cni-notices.html');soup=BeautifulSoup(raw.decode('utf8'),'html.parser');seen=set()
        for anchor in soup.find_all('a'):
            value=anchor.get('href') or anchor.get(':href') or ''
            match=re.search(r"(?:https?://[^'\"\s]+|\.?/?[^'\"\s]*)\.pdf",value)
            if not match:continue
            link=urljoin(url,match[0]);title=anchor.get_text(' ',strip=True)
            if not title or link in seen:continue
            seen.add(link)
            parent=anchor.find_parent('li') or anchor.parent
            dates=re.findall(r'20\d{2}-\d{2}-\d{2}',parent.get_text(' ',strip=True));day=dates[-1] if dates else None
            if day and not start<=day<=end:continue
            entry={'provider':'CNI','id':Path(link).stem,'title':title,'published_date':day,'source':link,
                'status':'publisher_notice_needs_effective_date_review'}
            try:
                raw=fetch(link,entry['id']+'.pdf')
                if not raw.startswith(b'%PDF-'):raise ValueError('Not a PDF')
                pdf=folder/(entry['id']+'.pdf');txt=pdf.with_suffix('.txt')
                subprocess.run(['pdftotext','-layout','-enc','UTF-8',str(pdf),str(txt)],capture_output=True,check=True,timeout=30)
                entry['detail_file']=str(txt.relative_to(ROOT))
                entry['index_codes_explicit_in_document']=sorted(set(re.findall(r'(?<![A-Z0-9])(?:\d{6}|CN\d{4})(?![A-Z0-9])',txt.read_text(encoding='utf8'))))
                entry['tracked_index_code_candidates']=sorted(set(entry['index_codes_explicit_in_document'])&known['CNI'])
            except Exception as error:entry['detail_error']=str(error)
            records.append(entry)
        if not seen:errors.append({'provider':'CNI','error':'No published PDF links extracted; do not infer no notices'})
    except Exception as error:errors.append({'provider':'CNI','error':str(error)})
    out={'checked_at_utc':datetime.now(timezone.utc).isoformat(),'start':start,'end':end,'records':records,'errors':errors,'sources':sources,
        'source_reference':'https://github.com/microsoft/qlib/blob/main/scripts/data_collector/cn_index/collector.py',
        'limits':'CSI keyword search and CNI public first-page links; full multilingual/provider archive completeness not established. Explicit codes are candidates, not proof of a date-effective mapping. No weights or fund mappings automatically replaced.'}
    (ROOT/'index-announcement-watch.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    print({'publisher_notices':len(records),'errors':errors,'records':[{k:r.get(k) for k in ('provider','title','published_date','index_codes_explicit_in_document','detail_error')} for r in records]})
if __name__=='__main__':main()
