"""Independent financial identities and cross-view reconciliation on public shards."""
import json
from decimal import Decimal as D
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent;P=ROOT/'data/public'
def read(p):return json.loads(p.read_text(encoding='utf8'))
def close(a,b):assert abs(D(str(a))-D(str(b)))<D('.02'),(a,b)
def main():
    m=read(P/'manifest.json');assert len(m['dates'])>=240
    latest=read(P/'latest.json');assert latest['as_of']==m['latest']
    seen=set();groups=0
    for d in m['dates']:
        day=d['as_of'];assert day not in seen;seen.add(day)
        radar=read(P/'dates'/day/'ROLLING_RADAR.json')
        assert len(radar['dates'])==6 and radar['dates']==sorted(set(radar['dates']))
        members=[c for g in radar['groups'] for c in g['member_codes']]
        assert len(members)==len(set(members)),('ETF double counted across indices',day)
        for g in radar['groups']:
            groups+=1
            # Financial units remain exactly as recorded by existing calculators.
            assert len(g['member_codes'])==len(set(g['member_codes']))
        hist=read(P/'dates'/day/'DISCLOSED_INDUSTRY_HISTORY.json')
        assert len(hist['sector_rows'])==31
        edges=read(P/'dates'/day/'PAST_EDGES.json')
        assert len(edges['funds'])==len({r[0] for r in edges['funds']})
        flows={i:D(0) for i in range(31)};bases=dict(flows)
        for code,parts in edges['funds']:
            for sector,flow,base in parts:flows[sector]+=D(flow);bases[sector]+=D(base)
        labels=read(P/'metadata/PAST_EDGES.json')['sectors']
        for row in hist['sector_rows']:
            if row['flow_cny'] is not None:
                i=labels.index(row['label']);close(flows[i],row['flow_cny']);close(bases[i],row['baseline_aum_cny'])
    assert (P/'latest.json').stat().st_size<2*1024*1024
    print({'windows':len(seen),'index_group_windows':groups,'all_sector_edges_reconciled':True})
if __name__=='__main__':main()
