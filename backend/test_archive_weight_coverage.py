"""Check exact-date archive preservation and sector/missing reconciliation."""
import json
from decimal import Decimal as D
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def main():
    read=lambda n:json.loads((ROOT/n).read_text(encoding='utf8'))
    archive=read('archived-index-weights.json');coverage=read('archive-weight-coverage.json');rows=read('archived-industry-weight-snapshots.json')
    assert len(rows)==len(archive['records'])==coverage['snapshot_count']
    assert len({(r['provider'],r['index_code'],r['economic_date']) for r in rows})==len(rows)
    assert coverage['index_count']==len(coverage['records'])
    raw={(r['provider'],r['index_code'],r['economic_date']):r for r in archive['records']}
    for r in rows:
        a=raw[(r['provider'],r['index_code'],r['economic_date'])]
        assert r['component_count']==len(a['components'])
        assert sum((D(c['weight']) for c in a['components']),D(0))==D(r['reported_weight_sum_pct'])
        total=sum(map(D,r['sector_weights_pct'].values()),D(0))+D(r['unknown_sector_weight_pct'])+D(r['rounding_residual_pct'])
        assert total==100 and not r['published_at']
    assert not coverage['strict_pit_verified'] and coverage['no_current_weight_backfill']
    assert all(not r.get('error') for r in archive['sample_original_files'])
    result={'historical_snapshots_checked':len(rows),'indices_checked':coverage['index_count'],
            'raw_constituent_rows':sum(r['component_count'] for r in rows),'original_xls_samples_passed':len(archive['sample_original_files']),
            'strict_daily_pit_completed':0,'no_date_fill':True,'no_normalization':True,'issues':0}
    (ROOT/'archive-weight-verification.json').write_text(json.dumps(result,indent=2),encoding='utf8');print(result)
if __name__=='__main__':main()
