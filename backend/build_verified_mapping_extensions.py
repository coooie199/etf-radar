"""Exact issuer-declared targets joined to unique official CSI/CNI names."""
import hashlib,json,re,unicodedata
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def norm(value):return re.sub(r'\s+','',unicodedata.normalize('NFKC',str(value or ''))).upper()
def main():
    read=lambda n:json.loads((ROOT/n).read_text(encoding='utf8'))
    catalogue=[]
    for row in read('exchange/csi-full-list.json')['data']:
        catalogue.append(('CSI',row['indexCode'],norm(row['indexName'])+('' if norm(row['indexName']).endswith('指数') else '指数'),row))
    for row in read('cni-index-catalog.json')['rows']:
        catalogue.append(('CNI',row['indexcode'],norm(row.get('indexfullcname')),row))
    metadata={r['indexCode']:r for r in read('exchange/csi-full-list.json')['data']}
    for row in read('all-index-catalog.json')['records']:
        for point in row.get('points',[])[:1]:
            name=norm(point.get('indexNameCnAll'))
            if name:catalogue.append(('CSI',row['code'],name,metadata.get(row['code'],{})))
    path=ROOT/'verified-target-extensions.json';prior=read(path.name)['records'] if path.exists() else []
    accepted={r['etf_code']:r for r in prior};conflicts=[]
    candidates=read('remaining-mapping-evidence.json')['selected']
    for entry in candidates:
        doc=entry['document'];code=entry['etf_code'];file=ROOT/'announcement-evidence/documents'/(doc['ID']+'.txt')
        if not file.exists():continue
        text=norm(file.read_text(encoding='utf8'))
        if code not in text and not (doc.get('FUNDCODE')==code and norm(doc['TITLE'])[:20] in text[:2000]):continue
        declarations=re.findall(r'(?:本基金的?标的指数(?:为|是)|标的指数[：:])([^。；;]{2,100}?指数)',text)
        choices=[(p,c,n,m) for p,c,n,m in catalogue if n and n in declarations]
        if len({(p,c) for p,c,_,_ in choices})!=1:continue
        provider,index,name,meta=choices[0]
        region=meta.get('regionEn') if provider=='CSI' else 'China Mainland' if not any(w in name for w in ('港股','香港','全球','日本','纳斯达克')) else 'non_mainland'
        record={'etf_code':code,'index_code':index,'index_name':name,'provider':provider,'relation_type':'tracking',
            'mapping_status':'issuer_exact_target_unique_official_catalogue','asset_bucket':'domestic_equity' if region=='China Mainland' else 'crossborder_equity',
            'source':f'https://pdf.dfcfw.com/pdf/H2_{doc["ID"]}_1.pdf','provider_source':'https://www.csindex.com.cn/' if provider=='CSI' else 'https://www.cnindex.com.cn/',
            'document_id':doc['ID'],'document_date':doc['PUBLISHDATE'][:10],'issuer_text_sha256':hashlib.sha256(file.read_bytes()).hexdigest(),
            'declared_target':name,'effective_from':None,'historical_validity':'current_identity_verified; historical validity not inferred from current document'}
        if code in accepted and (accepted[code]['provider'],accepted[code]['index_code'])!=(provider,index):conflicts.append({'etf_code':code,'prior':accepted[code],'candidate':record});continue
        accepted[code]=record
    out={'records':list(accepted.values()),'conflicts':conflicts,'rule':'Exact issuer target declaration and unique official full-name match; no fund-name inference or currency/version stripping'}
    path.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8');print({'verified_extensions':len(accepted),'codes':sorted(accepted),'conflicts':len(conflicts)})
if __name__=='__main__':main()
