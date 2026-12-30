"""Small dated index look-through view for colors/filtering, never current fill."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def main():
    rows=json.loads((ROOT/'archived-industry-weight-snapshots.json').read_text(encoding='utf8'));out={}
    for r in rows:
        key=r['provider']+':'+r['index_code']
        out.setdefault(key,[]).append({'economic_date':r['economic_date'],'sector_weights_pct':r['sector_weights_pct'],
            'unknown_sector_weight_pct':r['unknown_sector_weight_pct'],'published_at':None})
    for rows in out.values():rows.sort(key=lambda r:r['economic_date'])
    result={'indices':out,'method':'dated_historical_archive_proxy; original publication visibility unverified; no future economic-date use'}
    (ROOT.parent/'data/generated/index-industry-history-view.js').write_text('window.INDEX_INDUSTRY_HISTORY='+json.dumps(result,ensure_ascii=False,separators=(',',':'))+';',encoding='utf8')
    print({'indices':len(out)})
if __name__=='__main__':main()
