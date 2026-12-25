import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from runtime.progress_store import ProgressStore


class ProgressTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / 'progress.sqlite'
        self.store = ProgressStore(self.path)
        self.store.schedule('fictional', 'Fictional habit', '2026-12-25')

    def tearDown(self):
        self.store.close()
        self.directory.cleanup()

    def test_restart_retry_and_conflict(self):
        self.assertEqual(self.store.complete('fictional', '2026-12-25', True, 0), 1)
        self.store.close()
        self.store = ProgressStore(self.path)
        self.assertEqual(self.store.complete('fictional', '2026-12-25', True, 0), 1)
        with self.assertRaises(ValueError):
            self.store.complete('fictional', '2026-12-25', False, 0)
        self.assertTrue(self.store.day('2026-12-25')[0]['done'])

    def test_concurrent_same_update_is_one_version(self):
        def update(_):
            s = ProgressStore(self.path)
            try:
                return s.complete('fictional', '2026-12-25', True, 0)
            finally:
                s.close()
        with ThreadPoolExecutor(max_workers=4) as executor:
            self.assertEqual(list(executor.map(update, range(4))), [1] * 4)
        self.assertEqual(self.store.day('2026-12-25')[0]['version'], 1)

    def test_streak_uses_calendar_days_and_timezone(self):
        self.store.schedule('fictional', 'Fictional habit', '2026-12-24')
        self.store.complete('fictional', '2026-12-24', True, 0)
        now = datetime(2026, 12, 25, 12, tzinfo=timezone.utc)
        self.assertEqual(self.store.stats('UTC', now)['streak_days'], 1)
        self.store.complete('fictional', '2026-12-25', True, 0)
        self.assertEqual(self.store.stats('UTC', now)['streak_days'], 2)
        self.assertEqual(self.store.stats('Pacific/Kiritimati', now)['date'], '2026-12-26')
        self.assertEqual(self.store.stats('Pacific/Kiritimati', now)['scheduled_total'], 0)

    def test_missing_occurrence_and_invalid_values(self):
        with self.assertRaises(KeyError):
            self.store.complete('missing', '2026-12-25', True, 0)
        with self.assertRaises(ValueError):
            self.store.complete('fictional', '2026-12-25', 1, 0)
        with self.assertRaises(ValueError):
            self.store.schedule('fictional', 'Fictional habit', '20261225')


if __name__ == '__main__':
    unittest.main()
