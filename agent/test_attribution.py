"""Independent arithmetic fixtures and causal-evidence publication gates."""
import tempfile,unittest,sqlite3,json,os,sys
from pathlib import Path
from unittest.mock import patch
from decimal import Decimal as D
from bs4 import BeautifulSoup
from .core import Review,save,read
from .attribution import generate
from . import news,editor
from .model_gateway import ModelGateway
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT/'backend'))

class Attribution(unittest.TestCase):
    def setUp(self):
        (ROOT/'agent-data').mkdir(exist_ok=True)
        self.tmp=tempfile.TemporaryDirectory(dir=ROOT/'agent-data');self.root=Path(self.tmp.name);self.b=self.root/'backend';self.b.mkdir()
        (self.root/'reports').mkdir();(self.root/'data/generated').mkdir(parents=True)
        self.factors=patch('event_rules.split_factors',return_value={});self.factors.start()
        self.days=['2026-12-22','2026-12-23','2026-12-24','2026-12-25','2026-12-28','2026-12-29']
        funds=[{'etf_code':'010001','name':'样本甲','flow_cny':'200','baseline_aum_cny':'1000','end_aum_cny':'1100','index_identity':'CSI:123001','status':'weighted'},
               {'etf_code':'010002','name':'样本乙','flow_cny':'-60','baseline_aum_cny':'500','end_aum_cny':'450','index_identity':'CSI:123002','status':'weighted'}]
        rows=[{'label':'电子','flow_cny':'120','index_return_pct':'2','flow_ratio_pct':'20','etf_count':1},
              {'label':'银行','flow_cny':'20','index_return_pct':'-1','flow_ratio_pct':'2','etf_count':2}]
        save(self.b/'latest-industry-estimate.json',{'as_of':self.days[-1],'baseline_date':self.days[0],'dates':self.days,
            'fund_details':funds,'sector_rows':rows,'method':'fixture','included_etf_count':2,'weighted_etf_count':2,
            'weight_date_range':['2026-11-30'],'input_flow_cny':'140','allocated_sector_flow_cny':'140','unknown_flow_cny':'0',
            'index_weight_details':[{'provider':'CSI','index_code':'123001','sector_weights_pct':{'电子':'60','银行':'40'}},
                                    {'provider':'CSI','index_code':'123002','sector_weights_pct':{'银行':'100'}}]})
        save(self.b/'latest-industry-drilldown.json',{'sectors':['电子','银行'],'snapshots':[{'as_of':self.days[-1],
            'funds':[['010001',[[0,'120','600'],[1,'80','400']]],['010002',[[1,'-60','500']]]]}]})
        save(self.b/'sw-industry-price-history.json',{'records':[
            {'sector':'电子','prices':{'2026-12-28':'100','2026-12-29':'102'}},
            {'sector':'银行','prices':{'2026-12-28':'200','2026-12-29':'198'}}]})
        with sqlite3.connect(self.b/'history.sqlite') as db:
            db.executescript('CREATE TABLE shares(code,date,shares,source);CREATE TABLE nav(code,date,nav,source);')
            db.executemany('insert into shares values(?,?,?,?)',[('010001','2026-12-28','100','s1'),('010001','2026-12-29','110','s2'),('010002','2026-12-28','200','s1'),('010002','2026-12-29','190','s2')])
            db.executemany('insert into nav values(?,?,?,?)',[('010001','2026-12-29','2','n1'),('010002','2026-12-29','3','n2')])
        self.review=Review(self.root);self.facts=generate(self.root)
    def tearDown(self):self.factors.stop();self.tmp.cleanup()
    def evidence(self,published='2026-12-29',quote='相关政策受到关注'):
        raw='<html><head><meta property="article:published_time" content="2026-12-29T15:30:00+08:00"></head><body><h1>行业背景报道</h1>2026年12月29日 相关政策受到关注。</body></html>'
        def download(url):
            soup=BeautifulSoup(raw,'html.parser');return raw.encode(),soup,soup.get_text(' '),'行业背景报道',url
        return news.ingest(self.review,{'url':'https://www.cnfin.com/fixture','published_date':published,'sectors':['电子'],'quote':quote},downloader=download)
    def confirmed(self):
        r=self.evidence();return news.confirm(self.review,{'id':r['id'],'reviewer':'隔离测试','checked':True})
    def test_independent_day_and_window_arithmetic(self):
        f=self.facts;s={r['sector']:r for r in f['sectors']}
        self.assertEqual(D(f['totals']['day_input_cny']),D('-10'))
        self.assertEqual(D(s['电子']['day_flow_cny']),D('12'));self.assertEqual(D(s['银行']['day_flow_cny']),D('-22'))
        self.assertEqual(D(s['银行']['drivers']['day']['gross_in_cny']),D('8'))
        self.assertEqual(D(s['银行']['drivers']['day']['gross_out_cny']),D('-30'))
        self.assertTrue(any('没有五日净流出行业' in s for s in f['narrative']))
        self.assertEqual(D(s['银行']['day_return_pct']),D('-1'))
    def test_window_contribution_mismatch_blocks(self):
        path=self.b/'latest-industry-drilldown.json';v=read(path);v['snapshots'][0]['funds'][0][1][0][1]='999';save(path,v)
        with self.assertRaises(ValueError):generate(self.root)
    def test_same_date_nav_required(self):
        with sqlite3.connect(self.b/'history.sqlite') as db:db.execute("update nav set date='2026-12-28'")
        with self.assertRaises(ValueError):generate(self.root)
    def test_version_stable(self):self.assertEqual(self.facts['version'],generate(self.root)['version'])
    def test_future_news_blocked(self):
        with self.assertRaises(ValueError):self.evidence(published='2026-12-30')
    def test_missing_quote_blocked(self):
        with self.assertRaises(ValueError):self.evidence(quote='不存在的内容')
    def test_unreviewed_not_used_as_cause(self):
        self.evidence();d=editor.draft(self.review);self.assertEqual(d['hypotheses'],[]);self.assertEqual(d['unreviewed_news_count'],1)
    def test_reviewed_news_still_requires_publication_confirmation(self):
        self.confirmed();d=editor.draft(self.review);self.assertEqual(len(d['hypotheses']),1)
        with self.assertRaises(ValueError):editor.publish(self.review,{'id':d['id']})
        self.assertFalse((self.b/'agent-published-attribution.json').exists())
    def test_publish_and_preserve_version(self):
        self.confirmed();d=editor.draft(self.review)
        value=editor.publish(self.review,{'id':d['id'],'reviewer':'测试','checked':True,'confirmation':'确认发布 2026-12-29'})
        self.assertEqual(value['version'],self.facts['version']);self.assertEqual(value['status'],'published')
        self.assertTrue((self.review.store/'published'/(d['id']+'.json')).exists())
    def test_data_revision_blocks_old_draft(self):
        d=editor.draft(self.review)
        with sqlite3.connect(self.b/'history.sqlite') as db:db.execute("update nav set nav='4' where code='010001'")
        with self.assertRaises(ValueError):editor.publish(self.review,{'id':d['id'],'reviewer':'测试','checked':True,'confirmation':'确认发布 2026-12-29'})
    def test_tampered_source_blocks(self):
        e=self.confirmed();(self.root/e['raw_path']).write_bytes(b'changed')
        with self.assertRaises(ValueError):editor.draft(self.review)
    def test_model_cannot_invent_citations_or_numbers(self):
        e=self.confirmed()
        bads=[{'fact_id':'sector:电子','news_ids':['no-source'],'reason':'可能有新的背景，仍需核实'},
              {'fact_id':'sector:电子','news_ids':[e['id']],'reason':'可能流入了99亿元，仍需核实'},
              {'fact_id':'sector:银行','news_ids':[e['id']],'reason':'可能有新的背景，仍需核实'}]
        for h in bads:
            with self.assertRaises(ValueError):editor.validate_hypotheses({'hypotheses':[h]},self.facts,[e])
    def test_model_requires_explicit_enable(self):
        with patch.dict(os.environ,{'ETF_MODEL_ENABLED':'0'}):
            with patch('agent.model_gateway.requests.post') as call:
                with self.assertRaises(ValueError):ModelGateway().hypotheses({})
                call.assert_not_called()
    def test_private_source_rejected(self):
        for url in ('http://127.0.0.1:8765/','https://localhost/','file:///D:/secret','https://eastmoney.com.evil.test/'):
            with self.assertRaises(ValueError):news.allowed(url)
    def test_model_adapter_uses_bounded_packet_and_explicit_endpoint(self):
        from .model_gateway import ModelGateway
        class Response:
            ok=True
            def json(self):return {'choices':[{'message':{'content':'{"hypotheses":[]}'}}]}
        values={'ETF_MODEL_API_BASE':'https://example.test/v1','ETF_MODEL_NAME':'fixture','ETF_MODEL_KEY':'not-a-real-key','ETF_MODEL_ENABLED':'1'}
        with patch.dict(os.environ,values),patch('agent.model_gateway.requests.post',return_value=Response()) as call:
            result=ModelGateway().hypotheses({'facts':[],'news':[]})
            self.assertEqual(result,{'hypotheses':[]})
            self.assertEqual(call.call_args.args[0],'https://example.test/v1/chat/completions')
            self.assertEqual(call.call_args.kwargs['json']['max_tokens'],1200)
    def test_malformed_model_result_is_rejected(self):
        class Response:
            ok=True
            def json(self):return {'choices':[{'message':{'content':'not JSON'}}]}
        values={'ETF_MODEL_API_BASE':'https://example.test/v1','ETF_MODEL_NAME':'fixture','ETF_MODEL_KEY':'not-a-real-key','ETF_MODEL_ENABLED':'1'}
        with patch.dict(os.environ,values),patch('agent.model_gateway.requests.post',return_value=Response()):
            with self.assertRaises(ValueError):ModelGateway().hypotheses({})

if __name__=='__main__':unittest.main()
