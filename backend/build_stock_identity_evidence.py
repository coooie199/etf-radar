"""Historical security-name evidence; never imports archive weights into flows."""
import json,re
from collections import defaultdict
from pathlib import Path
from build_sw_exposure import stock_name
ROOT=Path(__file__).resolve().parent
def identity_name(value):
    # Listed security status suffixes are not part of the company identity.
    return re.sub(r'-(?:WD|UW|WU|U|W|D)$','',stock_name(value))
def main():
    read=lambda name:json.loads((ROOT/name).read_text(encoding='utf8'))
    pit={r['stock_code'] for r in read('sw-industry-pit-intervals.json')['records']}
    scope={(r['provider'],r['index_code']) for r in read('sw-industry-exposure.json')['records']}
    aliases=defaultdict(dict)
    for snap in read('archived-index-weights.json')['records']:
        if (snap['provider'],snap['index_code']) not in scope:continue
        for row in snap['components']:
            code=row['component_code'];name=identity_name(row['component_name'])
            if code not in pit or not re.fullmatch(r'\d{6}',code) or not name:continue
            aliases[code].setdefault(name,{'name':row['component_name'],'economic_date':snap['economic_date'],
                'source':snap['source'],'provider':snap['provider'],'index_code':snap['index_code'],
                'evidence_kind':'historical_archive_security_name_not_holdings_backfill'})
    out={'stocks':dict(aliases),'not_historical_name_validity_intervals':True,
         'method':'exact security name evidence from already archived domestic index components; no fuzzy renaming or weight use'}
    (ROOT/'stock-identity-evidence.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    print({'stock_codes':len(aliases),'exact_name_aliases':sum(map(len,aliases.values()))})
if __name__=='__main__':main()
