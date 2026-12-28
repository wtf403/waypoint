"""Existing habit occurrence store contract, fictional in-memory data only."""
from datetime import datetime,timezone
import unittest
from habits.runtime.progress_store import ProgressStore

class ProgressContract(unittest.TestCase):
    def setUp(self):
        self.store=ProgressStore(':memory:')
        self.addCleanup(self.store.close)
    def test_schedule_retry_and_versioned_completion(self):
        day='2026-01-01'
        self.store.schedule('fixture-habit','Fictional habit',day)
        self.store.schedule('fixture-habit','Fictional habit',day)
        self.assertEqual(self.store.day(day),[{'id':'fixture-habit','title':'Fictional habit','day':day,'done':False,'version':0}])
        self.assertEqual(self.store.complete('fixture-habit',day,True,0),1)
        self.assertEqual(self.store.complete('fixture-habit',day,True,0),1)
        with self.assertRaises(ValueError):self.store.complete('fixture-habit',day,False,0)
        self.assertEqual(self.store.complete('fixture-habit',day,False,1),2)
    def test_schedule_only_not_fake_progress(self):
        instant=datetime(2026,1,1,12,tzinfo=timezone.utc)
        self.assertEqual(self.store.stats('UTC',instant)['state'],'unknown')
        self.store.schedule('fixture-habit','Fictional habit','2026-01-01')
        self.assertEqual(self.store.stats('UTC',instant)['state'],'not_started')
        self.store.complete('fixture-habit','2026-01-01',True,0)
        result=self.store.stats('UTC',instant)
        self.assertEqual((result['state'],result['done'],result['streak_days']),('complete',1,1))
    def test_invalid_and_missing_occurrence(self):
        with self.assertRaises(ValueError):self.store.schedule('fixture-habit','Fictional','not-a-date')
        with self.assertRaises(ValueError):self.store.schedule('fixture-habit',' ','2026-01-01')
        with self.assertRaises(KeyError):self.store.complete('missing','2026-01-01',True,0)
if __name__=='__main__':unittest.main()
