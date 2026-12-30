"""Isolated financial-write gate and failure recovery tests. No real mapping edits."""
import base64,json,tempfile,unittest,sys
from pathlib import Path
from unittest.mock import patch
from .core import Review,save,read,sha
from .jobs import Jobs

ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT/'backend'))

class Workflow(unittest.TestCase):
    def setUp(self):
        folder=ROOT/'agent-data';folder.mkdir(exist_ok=True)
        self.tmp=tempfile.TemporaryDirectory(dir=folder);self.root=Path(self.tmp.name);b=self.root/'backend';b.mkdir()
        (self.root/'data/generated').mkdir(parents=True);(self.root/'reports').mkdir()
        self.before={'etf_code':'999999','name':'测试ETF','index_code':None,'index_identity':None,
            'verification_status':'pending','mapping_source':None,'lifecycle_status':'active','asset_bucket':'domestic_equity'}
        save(b/'etf-index-sector-ledger.json',{'records':[self.before]})
        save(b/'all-index-catalog.json',{'records':[{'code':'123456','source':'https://example.test/provider','points':[
            {'indexNameCnAll':'测试指数','indexNameCn':'测试','close':100}]}]})
        save(b/'rolling-radar-5d.json',{'snapshots':[{'as_of':'2026-12-29'}]})
        save(b/'nav-pending-audit.json',{'records':[]});save(b/'radar-data-gaps-latest.json',{'as_of':'2026-12-29','incomplete_groups':[]})
        save(b/'latest-industry-estimate.json',{'as_of':'2026-12-29','baseline_date':'2026-12-22','method':'fixture',
            'sector_rows':[{'label':'电子','flow_cny':'100','index_return_pct':'1','etf_count':1}],
            'included_etf_count':1,'weighted_etf_count':1,'weight_date_range':['2026-11-30'],'unknown_flow_cny':'0'})
        self.review=Review(self.root)
    def tearDown(self):self.tmp.cleanup()
    def proposal(self,text='基金代码999999。 本基金标的指数为测试指数。'):
        e=self.review.upload({'name':'proof.txt','content':base64.b64encode(text.encode()).decode(),'source_url':'https://example.test/issuer'})
        return self.review.propose({'evidence_id':e['id'],'etf_code':'999999','index_key':'CSI:123456',
            'published_date':'2026-12-01','effective_from':'2026-12-02'})
    def approve(self,p):return self.review.approve(p['id'],{'confirmation':'确认更新 999999','reviewer':'隔离测试','evidence_reviewed':True})
    def test_upload_and_proposal_never_change_mapping(self):
        p=self.proposal();self.assertEqual(p['status'],'needs_confirmation')
        self.assertEqual(self.review.ledger()[0],self.before)
        self.assertFalse((self.root/'backend/human-approved-mappings.json').exists())
    def test_wrong_code_or_ambiguous_text_blocked(self):
        p=self.proposal('基金代码888888。 本基金标的指数为测试指数。')
        self.assertEqual(p['status'],'needs_evidence')
        with self.assertRaises(ValueError):self.approve(p)
    def test_explicit_approval_and_stale_revision(self):
        p=self.proposal()
        with self.assertRaises(ValueError):self.review.approve(p['id'],{})
        save(self.root/'backend/etf-index-sector-ledger.json',{'records':[{**self.before,'verification_status':'unmatched'}]})
        with self.assertRaises(ValueError):self.approve(p)
    def test_tampered_evidence_blocked(self):
        p=self.proposal();e=self.review.get('evidence',p['evidence_id']);(self.root/e['path']).write_bytes(b'changed')
        with self.assertRaises(ValueError):self.approve(p)
    def test_failed_rebuild_rolls_back(self):
        p=self.approve(self.proposal());source=self.root/'backend/etf-index-sector-ledger.json';raw=source.read_bytes()
        def fail(script):source.write_text('{}');raise RuntimeError('fixture failure')
        Jobs(self.review).run(p,executor=fail)
        self.assertEqual(source.read_bytes(),raw)
        self.assertFalse((self.root/'backend/human-approved-mappings.json').exists())
        self.assertEqual(self.review.all('job')[0]['status'],'failed')
    def test_confirmed_apply_executes_builders(self):
        p=self.approve(self.proposal());steps=[];Jobs(self.review).run(p,executor=lambda s:steps.append(s))
        self.assertEqual(self.review.get('proposal',p['id'])['status'],'applied')
        self.assertIn('verify_rolling_latest',steps)
        self.assertEqual(read(self.root/'backend/human-approved-mappings.json')['records'][0]['effective_from'],'2026-12-02')
    def test_effective_date_boundaries(self):
        import review_overrides as o
        item={'etf_code':'999999','effective_from':'2026-12-02','index_name':'测试指数','target':{'index_code':'123456','provider':'CSI'}}
        with patch.object(o,'records',return_value=[item]):
            self.assertIsNone(o.active('999999','2026-12-01'))
            self.assertTrue(o.active('999999','2026-12-02'))
            self.assertTrue(o.changed('999999','2026-12-01','2026-12-03'))
            self.assertFalse(o.changed('999999','2026-12-02','2026-12-03'))
    def test_unapproved_records_cannot_create_overrides(self):
        self.proposal();self.assertFalse((self.root/'backend/human-approved-mappings.json').exists())

if __name__=='__main__':unittest.main()
