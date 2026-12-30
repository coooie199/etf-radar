"""Refresh provider catalogues while retaining raw versions, hashes and failures."""
import hashlib,json,subprocess
from datetime import datetime,timezone
from pathlib import Path
import requests
ROOT=Path(__file__).resolve().parent

def main():
    observed=datetime.now(timezone.utc);records=[]
    targets=[('hsi/index_catalogue_sc','https://www.hsi.com.hk/content/dam/wpb/hsil/index/index_catalogue_sc.pdf'),
             ('global-indices/NDX','https://indexes.nasdaq.com/docs/FS_NDX.pdf'),
             ('global-indices/NBI','https://indexes.nasdaq.com/docs/FS_NBI.pdf'),
             ('global-indices/NKY','https://indexes.nikkei.co.jp/nkave/archives/file/nikkei_stock_average_factsheet_en.pdf'),
             ('global-indices/SPX','https://s3.amazonaws.com/bca2.0/fs-sp-500.pdf')]
    targets.append(('global-indices/XIN9','https://www.lseg.com/content/dam/ftse-russell/en_us/documents/other/ftse-russell-linked-etps-apac.pdf'))
    targets.extend([('global-indices/DAX','https://www.stoxx.com/document/Bookmarks/CurrentFactsheets/DAX.pdf'),('global-indices/PX1','https://live.euronext.com/sites/default/files/documentation/index-rules2/CAC_Index_Family_Rulebook.pdf')])
    for name,url in targets:
        path=ROOT/'mapping-evidence'/name;path.parent.mkdir(exist_ok=True,parents=True)
        try:
            response=requests.get(url,timeout=35);response.raise_for_status()
            raw=response.content
            if not raw.startswith(b'%PDF-'):raise ValueError('Provider catalogue is not PDF')
            digest=hashlib.sha256(raw).hexdigest()
            archive=path.parent/'versions';archive.mkdir(exist_ok=True)
            version=archive/(path.name+'-'+digest+'.pdf')
            if not version.exists():version.write_bytes(raw)
            # Write to working cache only after successful PDF extraction.
            tmp=path.with_suffix('.download.pdf');txt=path.with_suffix('.download.txt');tmp.write_bytes(raw)
            subprocess.run(['pdftotext','-layout','-enc','UTF-8',str(tmp),str(txt)],check=True,capture_output=True,timeout=30)
            if txt.stat().st_size<100:raise ValueError('Catalogue extraction empty')
            tmp.replace(path.with_suffix('.pdf'));txt.replace(path.with_suffix('.txt'))
            records.append({'url':url,'observed_at':observed.isoformat(),'sha256':digest,'status':'downloaded'})
        except Exception as error:
            records.append({'url':url,'observed_at':observed.isoformat(),'status':'refresh_failed_cached_evidence_only',
                            'error':str(error),'cached_pdf_available':path.with_suffix('.pdf').exists()})
    out=ROOT/'mapping-evidence/provider-catalogue-refresh'
    out.mkdir(exist_ok=True)
    (out/(observed.strftime('%Y%m%dT%H%M%S')+'.json')).write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(records,ensure_ascii=False))

if __name__=='__main__':main()
