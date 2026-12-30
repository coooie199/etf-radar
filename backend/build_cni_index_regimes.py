"""Derive index-wide regime events from the manually read issuer notices."""
import json

from build_universe import ROOT

DEFINITIONS = [
    ('987022','2026-12-14','国证港股通互联网指数编制方案修订',['159170']),
    ('980027','2026-09-21','国证新能源电池指数更名并修订为国证储能电池指数',['159305']),
    ('399019','2026-06-15','创业板中盘200指数更名并修订为创业板200指数',['159571','159572']),
]


def main():
    documents={r['etf_code']:r for r in json.loads((ROOT/'cni-verified-changes.json').read_text(encoding='utf8'))['records']}
    rows=[]
    for index,day,description,codes in DEFINITIONS:
        evidence=[documents[code] for code in codes]
        if any(r['effective_date']!=day for r in evidence):
            raise ValueError(f'{index} announcement dates disagree')
        rows.append({'index_code':index,'effective_date':day,'description':description,
                     'issuer_notices':[{'etf_code':r['etf_code'],'url':r['issuer_document_url'],
                                        'pdf_sha256':r['pdf_sha256']} for r in evidence]})
    out={'records':rows,'rule':'An index-level change applies to every ETF mapped to that index during the effective window.',
         'caution':'Index-provider methodology notice should also be checked directly before production publication.'}
    (ROOT/'cni-index-regime-events.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    print(len(rows))


if __name__=='__main__':main()
