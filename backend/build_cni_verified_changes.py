"""Record event dates read from five issuer announcements, with PDF checksums."""
import hashlib
import json

from build_universe import ROOT

EVENTS = [
    ('159170','2026-12-14','index_methodology_revision','国证港股通互联网指数编制方案修订','AN202612131832673295'),
    ('159305','2026-09-21','index_name_and_methodology_revision','国证新能源电池指数更名为国证储能电池指数','AN202609171829518492'),
    ('159571','2026-06-15','index_name_and_methodology_revision','创业板中盘200指数更名为创业板200指数','AN202606091823393602'),
    ('159572','2026-06-15','index_name_and_methodology_revision','创业板中盘200指数更名为创业板200指数','AN202606101823431610'),
    ('159695','2026-06-15','prospectus_rule_revision','国证通信指数纳入北交所股票后修订申赎规则','AN202606111823456848'),
]


def main():
    rows=[]
    for code,day,kind,detail,document_id in EVENTS:
        path=ROOT/'announcement-evidence'/'documents'/f'{document_id}.pdf'
        rows.append({'etf_code':code,'effective_date':day,'event_type':kind,'detail':detail,
                     'issuer_document_url':f'https://pdf.dfcfw.com/pdf/H2_{document_id}_1.pdf',
                     'pdf_sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    result={'records':rows,'note':'Dates and descriptions manually checked against issuer announcement text. Events may be incomplete.'}
    (ROOT/'cni-verified-changes.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(len(rows))


if __name__=='__main__':main()
