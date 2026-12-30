"""Verified same-day reuse is allowed; carrying shares to a new day is forbidden."""
import sys,sqlite3,unittest,subprocess
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'backend'))
import cloud_update as c
class Shares(unittest.TestCase):
    def db(self,n,day):
        db=sqlite3.connect(':memory:');db.execute('create table shares(code text,date text,exchange text)')
        db.executemany('insert into shares values(?,?,?)',[(str(i).zfill(6),day,'SSE') for i in range(n)]);return db
    def test_same_verified_day(self):
        with self.db(1001,'2026-12-29') as db,patch.object(c,'run',side_effect=RuntimeError('source unavailable')),patch.object(c,'read',return_value={'latest':'2026-12-29'}):
            self.assertEqual(len(c.shares(db,'2026-12-29')),1001)
    def test_new_day_is_not_carried(self):
        with self.db(1001,'2026-12-30') as db,patch.object(c,'run',side_effect=RuntimeError('source unavailable')),patch.object(c,'read',return_value={'latest':'2026-12-29'}):
            with self.assertRaises(RuntimeError):c.shares(db,'2026-12-30')
    def test_insufficient_cache(self):
        with self.db(10,'2026-12-29') as db,patch.object(c,'run',side_effect=RuntimeError('source unavailable')),patch.object(c,'read',return_value={'latest':'2026-12-29'}):
            with self.assertRaises(RuntimeError):c.shares(db,'2026-12-29')
if __name__=='__main__':unittest.main()
