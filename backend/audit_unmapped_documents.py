"""未映射ETF：用招募说明书核对跟踪标的名称，代码仅作待复核候选。"""
import json,re
from collections import Counter
from build_universe import ROOT

def compact(x):return re.sub(r'\s+','',x or '').replace('（','(').replace('）',')')

def main():
    funds=[x for x in json.loads((ROOT/'unmapped-etf-audit.json').read_text(encoding='utf8'))['records'] if x['candidate_group']=='stock_related_candidate']
    results=[]
    for fund in funds:
        code=fund['code']
        page=ROOT/'announcement-evidence'/'unmapped-legal-lists'/f'{code}.json'
        if not page.exists():
            results.append({'code':code,'status':'announcement_list_missing'});continue
        rows=json.loads(page.read_text(encoding='utf8'))['records']
        docs=sorted((r for r in rows if '招募说明书' in r['TITLE'] and r['PUBLISHDATE'][:10]<='2026-12-18'),key=lambda r:r['PUBLISHDATE'])
        if not docs:
            results.append({'code':code,'status':'prospectus_missing'});continue
        doc=docs[-1];path=ROOT/'announcement-evidence'/'documents'/(doc['ID']+'.txt')
        if not path.exists():
            results.append({'code':code,'status':'prospectus_not_downloaded','document_id':doc['ID']});continue
        text=compact(path.read_text(encoding='utf8'));tracking=compact(fund['secondary_tracking_name'])
        found=bool(tracking and tracking in text)
        contexts=list(dict.fromkeys(re.findall(r'(?:标的|跟踪|拟合)?指数代码[:：]?([A-Za-z0-9]{6,8})',text)))
        results.append({'code':code,'secondary_tracking_name':fund['secondary_tracking_name'],
                        'prospectus_tracking_name_found':found,'index_code_candidates':contexts,
                        'document_id':doc['ID'],'document_date':doc['PUBLISHDATE'][:10],
                        'document_url':f'https://pdf.dfcfw.com/pdf/H2_{doc["ID"]}_1.pdf',
                        'status':'issuer_name_supported_code_pending' if found else 'manual_name_review'})
    summary=dict(Counter(x['status'] for x in results))
    (ROOT/'unmapped-prospectus-audit.json').write_text(json.dumps({'summary':summary,'records':results,
        'note':'招募说明书中的跟踪名称可作为基金管理人证据；代码候选仍须指数提供方确认。'},ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(summary,ensure_ascii=False))

if __name__=='__main__':main()
