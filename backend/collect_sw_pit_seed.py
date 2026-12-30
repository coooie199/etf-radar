"""Refresh official SW historical assignments with the validated CA bundle."""
import json,hashlib
from pathlib import Path
from datetime import datetime,timezone
import requests,pandas as pd
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'industry-exposure/pit-seed'
def main():
    bundle=OUT/'sws-ca-bundle.pem'
    if not bundle.exists():raise ValueError('Missing verified site CA bundle; do not disable TLS verification')
    evidence=[]
    archive=OUT/'archive'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    archive.mkdir(parents=True,exist_ok=True)
    for name,minimum in [('SwClassCode_2021.xls',400),('StockClassifyUse_stock.xls',5000)]:
        url='https://www.swsresearch.com/swindex/pdf/SwClass2021/'+name
        response=requests.get(url,headers={'User-Agent':'Mozilla/5.0','Referer':'https://www.swsresearch.com/institute_sw/allIndex/downloadCenter/industryType'},verify=str(bundle),timeout=40)
        response.raise_for_status();temp=OUT/('official-'+name+'.tmp')
        temp.write_bytes(response.content)
        frame=pd.read_excel(temp,engine='xlrd')
        if len(frame)<minimum:raise ValueError('Incomplete official workbook: '+name)
        temp.replace(OUT/('official-'+name))
        (archive/name).write_bytes(response.content)
        evidence.append({'url':url,'rows':len(frame),'sha256':hashlib.sha256(response.content).hexdigest(),
                         'retrieved_at':datetime.now(timezone.utc).isoformat(),'tls_verification':True})
    (OUT/'official-download-provenance.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding='utf8')
    (archive/'provenance.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(evidence,ensure_ascii=False))
if __name__=='__main__':main()
