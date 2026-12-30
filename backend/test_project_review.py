"""Check the review's result packet, arithmetic, citations and reader artifact."""
import csv,hashlib,json,re
from decimal import Decimal as D
from pathlib import Path
from urllib.parse import unquote,urlsplit
ROOT=Path(__file__).resolve().parent.parent
def main():
    folder=ROOT/'reports';facts=json.loads((folder/'project-review-attribution-input.json').read_text(encoding='utf8'))
    text=(folder/'PROJECT_REVIEW.md').read_text(encoding='utf8')
    if facts.get('latest_industry_only'):
        assert len(facts['sector_results'])==31
        assert sum((D(r['flow_cny']) for r in facts['sector_results'] if r['flow_cny'] is not None),D(0))==D(facts['known_industry_flow_cny'])
        assert D(facts['known_industry_flow_cny'])+D(facts['unknown_flow_cny'])==D(facts['input_sample_flow_cny'])
        for row in facts['data_provenance']:
            p=ROOT/row['file'];assert p.stat().st_size==row['bytes'];assert hashlib.sha256(p.read_bytes()).hexdigest()==row['sha256']
        for target in re.findall(r'\[[^\]]+\]\(([^)]+)\)',text):
            path=urlsplit(target)
            if not path.scheme and path.path:assert (folder/unquote(path.path)).resolve().is_file(),target
        assert '不用当前权重倒填一年' in text
        print({'latest_strategy_report':'passed','sector_rows':31,'source_hashes':len(facts['data_provenance'])});return
    assert len(re.findall(r'^## ',text,re.M))==13
    table_count=0;width=None
    for line in text.splitlines():
        if line.startswith('|'):
            columns=len(line.split('|'))-2
            if width is None:width=columns;table_count+=1
            assert columns==width
        else:width=None
    for target in re.findall(r'\[[^\]]+\]\(([^)]+)\)',text):
        path=urlsplit(target)
        if path.scheme:assert path.scheme in ('https','http');continue
        if path.path:assert (folder/unquote(path.path)).resolve().is_file(),path.path
    for row in facts['data_provenance']:
        p=ROOT/row['file'];assert p.stat().st_size==row['bytes'];assert hashlib.sha256(p.read_bytes()).hexdigest()==row['sha256']
    sectors=list(csv.DictReader((folder/'project-review-sector-results.csv').open(encoding='utf-8-sig')))
    assert len(sectors)==31 and {r['as_of'] for r in sectors}=={facts['observation_as_of']}
    known=sum((D(r['flow_cny']) for r in sectors if r['flow_cny']),D(0))
    assert known==D(facts['known_industry_flow_cny'])
    assert known+D(facts['unknown_flow_cny'])==D(facts['input_sample_flow_cny'])
    worked=list(csv.DictReader((folder/'project-review-worked-etf.csv').open(encoding='utf-8-sig')))
    assert len(worked)==6 and worked[0]['daily_flow_cny']==''
    for prev,day in zip(worked,worked[1:]):
        value=(D(day['shares'])-D(prev['shares'])*D(day['split_factor']))*D(day['unit_nav_cny'])
        assert value==D(day['daily_flow_cny'])
    assert sum((D(r['daily_flow_cny']) for r in worked[1:]),D(0))==D(facts['real_worked_etf']['window_flow_cny'])
    for contributor in facts['electronics_top_contributors']:
        for doc in contributor['historical_report_sources']:
            assert all(doc['published_date']<date and doc['economic_date']<=date for date in doc['used_for_dates'])
            for suffix,field in [('pdf','pdf_sha256'),('txt','extracted_text_sha256')]:
                path=ROOT/'backend/announcement-evidence/documents'/(doc['document_id']+'.'+suffix)
                assert path.exists() and hashlib.sha256(path.read_bytes()).hexdigest()==doc[field]
    assert facts['causal_claims_verified'] is False and not facts['news_evidence']
    result={'chapters':13,'report_tables':table_count,'sector_rows':31,'worked_example_days':5,
            'all_source_hashes_match':True,'allocation_reconciled':True,'all_local_report_links_valid':True,
            'news_causation_not_invented':True,'issues':0}
    (ROOT/'backend/project-review-verification.json').write_text(json.dumps(result,indent=2),encoding='utf8');print(result)
if __name__=='__main__':main()
