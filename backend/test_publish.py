import copy
import json
import unittest
from pathlib import Path
from publish import validate

class PublishTests(unittest.TestCase):
    def test_published_snapshot(self):
        raw=(Path(__file__).resolve().parent.parent/'data/live.js').read_text(encoding='utf8')
        data=json.loads(raw.removeprefix('window.LIVE_DATA=').removesuffix(';'))
        self.assertEqual(len(data['groups']),12)
        self.assertFalse(data['errors'])
        for group in data['groups']:
            validate(group)
            self.assertEqual(len(group['etfs']),group['count'])
        navs=[s for s in data['supplements'] if s['kind']=='nav']
        self.assertEqual(len(navs),3)
        for nav in navs:
            self.assertTrue(nav['ok'])
            self.assertEqual(len(nav['rows']),20)
            self.assertTrue(all(float(row['DWJZ'])>0 for row in nav['rows']))

    def test_bad_data_rejected(self):
        for points in [[],[{'date':'20261218','shares_yi':None}],
                       [{'date':'20261218','shares_yi':-1}],
                       [{'date':'20261218','shares_yi':1},{'date':'20261218','shares_yi':2}]]:
            with self.assertRaises(ValueError):validate({'points':points})

if __name__=='__main__':unittest.main()
