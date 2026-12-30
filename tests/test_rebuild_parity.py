"""Compare a normalized clean rebuild with the original local research outputs."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
def main():
    checked=0
    for name in ('rolling-radar-5d.json','rolling-etf-flows.json','disclosed-industry-history.json','industry-drilldown.json','sector-crossborder-5d.json','full-report-industry-history.json'):
        original=json.loads((ROOT/'backend'/name).read_text(encoding='utf8'))
        rebuilt=json.loads((ROOT/'repository/backend'/name).read_text(encoding='utf8'))
        for i,(left,right) in enumerate(zip(original['snapshots'],rebuilt['snapshots'])):
            assert left==right,(name,i,[k for k in left if left[k]!=right.get(k)])
            checked+=1
        assert len(original['snapshots'])==len(rebuilt['snapshots'])
    a=json.loads((ROOT/'backend/latest-industry-estimate.json').read_text(encoding='utf8'))
    b=json.loads((ROOT/'repository/backend/latest-industry-estimate.json').read_text(encoding='utf8'))
    for key in a:
        if key!='index_weight_details':assert a[key]==b[key],key
    result={'identical_rebuilt_snapshots':checked,'latest_all_financial_values_unchanged':True}
    (ROOT/'browser-check/rebuild-parity.json').write_text(json.dumps(result),encoding='utf8');print(result)
if __name__=='__main__':main()
