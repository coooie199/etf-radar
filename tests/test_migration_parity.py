"""Compare every original window with lossless JSON splits before replacement."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent;P=ROOT/'data/public'
PAIRS={'rolling-radar-5d.json':'ROLLING_RADAR','rolling-etf-flows.json':'ROLLING_ETF_FLOWS','disclosed-industry-history.json':'DISCLOSED_INDUSTRY_HISTORY','industry-drilldown.json':'PAST_EDGES','sector-crossborder-5d.json':'SECTOR_CROSSBORDER','full-report-industry-history.json':'FULL_REPORT_HISTORY'}
def main():
    count=0
    for source,module in PAIRS.items():
        original=json.loads((ROOT/'backend'/source).read_text(encoding='utf8'))
        for snap in original['snapshots']:
            actual=json.loads((P/'dates'/snap['as_of']/(module+'.json')).read_text(encoding='utf8'))
            assert actual==snap,(source,snap['as_of']);count+=1
    latest=json.loads((ROOT/'backend/latest-industry-estimate.json').read_text(encoding='utf8'))
    compact=json.loads((P/'latest.json').read_text(encoding='utf8'))
    for key,val in compact.items():
        if key!='index_weight_details':assert latest[key]==val,key
    print({'unchanged_full_snapshots':count,'latest_financial_values_unchanged':True})
if __name__=='__main__':main()
