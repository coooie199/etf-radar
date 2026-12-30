"""Named issuer disclosures plus identified provider factsheets, with namespaces."""
import hashlib,json,re
from pathlib import Path
from build_hsi_relationships import compact
ROOT=Path(__file__).resolve().parent
CONFIG=[('NBI','NASDAQ',['纳斯达克生物科技指数'],'https://indexes.nasdaq.com/docs/FS_NBI.pdf',['NASDAQ','Biotechnology','NBI']),
        ('SPX','SPDJI',['标准普尔500指数','标普500指数'],'https://www.spglobal.com/spdji/en/indices/equity/sp-500/',['S&P 500','SPX']),
        ('NKY','NIKKEI',['东京日经225指数','日经225指数'],'https://indexes.nikkei.co.jp/nkave/archives/file/nikkei_stock_average_factsheet_en.pdf',['Nikkei 225','NKY']),
        ('DAX','STOXX',['法兰克福DAX指数','德国法兰克福DAX指数','德国DAX指数'],'https://www.stoxx.com/document/Bookmarks/CurrentFactsheets/DAX.pdf',['DAX','DE0008469008']),
        ('PX1','EURONEXT',['法国CAC40指数','CAC40指数'],'https://live.euronext.com/sites/default/files/documentation/index-rules2/CAC_Index_Family_Rulebook.pdf',['CAC 40','FR0003500008','PX1'])]

def main():
    read=lambda p:json.loads(p.read_text(encoding='utf8'))
    records=[];pending=[]
    for code,provider,aliases,url,markers in CONFIG:
        directory=ROOT/'mapping-evidence/global-indices';pdf=directory/(code+'.pdf');txt=directory/(code+'.txt')
        if not pdf.exists() or not txt.exists():continue
        catalog=txt.read_text(encoding='utf8')
        if not all(s.lower() in catalog.lower() for s in markers):raise ValueError('Provider identity not confirmed: '+code)
        for fund in read(ROOT/'etf-index-sector-ledger.json')['records']:
            if fund['verification_status']!='pending' and fund['mapping_status']!='issuer_and_additional_provider_document':continue
            if compact(fund.get('index_name')) not in aliases:continue
            etf=fund['etf_code'];docs={}
            for folder in ('pending-legal-lists','unmapped-legal-lists','mapping-lists','mapping-all-lists','unmapped-all-lists'):
                p=ROOT/'announcement-evidence'/folder/(etf+'.json')
                if p.exists():
                    for d in read(p).get('records',[]):
                        if any(k in d.get('TITLE','') for k in ('招募说明书','产品资料概要','季度报告','中期报告','年度报告')):docs[d['ID']]=d
            proof=None
            for d in sorted(docs.values(),key=lambda a:a.get('PUBLISHDATE',''),reverse=True):
                p=ROOT/'announcement-evidence/documents'/(d['ID']+'.txt')
                if not p.exists():continue
                text=compact(p.read_text(encoding='utf8'));title=compact(d.get('TITLE',''))
                owner=etf in text or d.get('FUNDCODE')==etf and len(title)>=20 and title[:20] in text[:2000]
                if owner and any(re.search(r'(?:标的指数|跟踪标的|业绩比较基准).{0,100}'+re.escape(a),text) for a in aliases):
                    proof={'document_id':d['ID'],'document_date':d.get('PUBLISHDATE','')[:10],'source':f'https://pdf.dfcfw.com/pdf/H2_{d["ID"]}_1.pdf','sha256':hashlib.sha256(p.read_bytes()).hexdigest()};break
            if not proof:pending.append({'etf_code':etf,'reason':'issuer_context_not_confirmed'});continue
            records.append({'etf_code':etf,'index_code':code,'index_name':fund['index_name'],'provider':provider,
                'relation_type':'tracking','mapping_status':'issuer_and_additional_provider_document',
                'source':proof['source'],'provider_source':url,'issuer_evidence':proof,'asset_bucket':'crossborder_equity',
                'catalogue_sha256':hashlib.sha256(pdf.read_bytes()).hexdigest(),
                'catalogue_download_source':'https://s3.amazonaws.com/bca2.0/fs-sp-500.pdf' if code=='SPX' else url,
                'catalogue_source_tier':'provider_document_third_party_mirror' if code=='SPX' else 'official_provider_host',
                'historical_validity':'requires_point_in_time_review'})
    (ROOT/'additional-provider-relationships.json').write_text(json.dumps({'records':records,'pending':pending},ensure_ascii=False,indent=2),encoding='utf8')
    print({'verified':len(records),'pending_issuer_proof':len(pending)})

if __name__=='__main__':main()
