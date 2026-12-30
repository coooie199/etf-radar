"""Isolated event fixtures; never inject fake events into production files."""
import unittest,subprocess,sys
from unittest.mock import patch
from decimal import Decimal as D
from check_critical_announcements import extract
from event_rules import mapping_at,window_mapping_changed,prior_report_after_event,dated_groups
import fund_status
def doc(title,text):
    return extract({'etf_code':'888888','document':{'ID':'AN_TEST','TITLE':title,'PUBLISHDATE':'2026-12-20'}},text,{'888888','777777'})
class Events(unittest.TestCase):
    def test_writer_lock_excludes_other_process(self):
        from update_lock import daily_writer_lock
        from pathlib import Path
        path=Path(__file__).with_suffix('.test.lock')
        code=f"import sys;sys.path.insert(0,'backend');from update_lock import daily_writer_lock\nwith daily_writer_lock({str(path)!r}):print('unexpected second writer')"
        with daily_writer_lock(path):
            result=subprocess.run([sys.executable,'-c',code],capture_output=True,text=True)
            self.assertNotEqual(result.returncode,0)
            self.assertIn('Another daily update',result.stderr)
        with daily_writer_lock(path):pass
    def test_publication_is_not_effective(self):
        row=doc('基金份额折算公告','基金代码888888；公告日期2026年12月20日。')
        self.assertEqual(row['status'],'needs_review');self.assertIsNone(row['effective_date'])
    def test_split_direction_and_zero_flow(self):
        row=doc('基金份额折算结果公告','基金代码888888，基金份额折算日为2026年12月22日，每1份原基金份额折算为2份。')
        self.assertEqual(row['status'],'confirmed');self.assertEqual(row['effective_date'],'2026-12-22')
        self.assertEqual((D(20)-D(10)*D(row['shares_per_old_share']))*D('1.2'),0)
    def test_multiple_fund_identity_blocks(self):
        row=doc('份额折算','888888和777777，折算日为2026年12月22日，每1份基金份额折算为2份')
        self.assertEqual(row['status'],'needs_review')
    def test_future_delist(self):
        row=doc('基金终止上市公告','基金代码888888，终止上市日：2026年12月31日')
        with patch('event_rules.confirmed_events',return_value=[row]):
            self.assertEqual(fund_status.lifecycle('888888','2026-12-28'),'active')
            self.assertEqual(fund_status.lifecycle('888888','2026-12-31'),'delisted')
    def test_last_operation_inclusive(self):
        row=doc('基金清算报告','基金代码888888，最后运作日（2026年11月13日），基金已清算。')
        with patch('event_rules.confirmed_events',return_value=[row]):
            self.assertTrue(fund_status.active('888888','2026-11-13'))
            self.assertEqual(fund_status.lifecycle('888888','2026-11-14'),'liquidating')
    def test_tracking_boundaries_and_old_holdings(self):
        row=doc('变更标的指数公告','基金代码888888，自2026年12月22日起变更标的指数，原标的指数代码000300.CSI，新标的指数代码399001.CNI')
        self.assertEqual(row['status'],'confirmed')
        self.assertEqual(mapping_at('888888','2026-12-21',{},[row])['index_code'],'000300')
        self.assertEqual(mapping_at('888888','2026-12-22',{},[row])['index_code'],'399001')
        self.assertTrue(window_mapping_changed('888888','2026-12-21','2026-12-28',[row]))
        self.assertFalse(window_mapping_changed('888888','2026-12-22','2026-12-29',[row]))
        self.assertFalse(prior_report_after_event({'economic_date':'2026-09-30'},'888888','2026-12-22',[row]))
    def test_provider_collision(self):
        groups={'000001':[{'code':'888888','provider':'CSI','index_name':'A'},{'code':'777777','provider':'CNI','index_name':'B'}]}
        with self.assertRaises(ValueError):dated_groups(groups,'2026-12-28',[])
if __name__=='__main__':unittest.main()
