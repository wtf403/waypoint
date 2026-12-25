"""Persistent Waypoint daily occurrences; callers must enforce owner authorization."""
from datetime import date, datetime, timedelta, timezone
import sqlite3
from zoneinfo import ZoneInfo


class ProgressStore:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute('PRAGMA foreign_keys=ON')
        self.db.executescript('''
          CREATE TABLE IF NOT EXISTS habits(
            id TEXT PRIMARY KEY, title TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS occurrences(
            habit_id TEXT NOT NULL REFERENCES habits(id), day TEXT NOT NULL,
            done INTEGER NOT NULL DEFAULT 0 CHECK(done IN (0,1)),
            version INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(habit_id,day));
        ''')

    def close(self):
        self.db.close()

    def day(self, day):
        self._day(day)
        return [dict(id=row[0], title=row[1], day=day, done=bool(row[2]), version=row[3])
                for row in self.db.execute('''SELECT h.id,h.title,o.done,o.version
                  FROM occurrences o JOIN habits h ON h.id=o.habit_id
                  WHERE o.day=? ORDER BY h.id''', (day,))]

    def schedule(self, habit_id, title, day):
        self._day(day)
        if not isinstance(habit_id, str) or not 1 <= len(habit_id) <= 128:
            raise ValueError('invalid habit id')
        if not isinstance(title, str) or not title.strip() or len(title) > 256:
            raise ValueError('invalid title')
        with self.db:
            self.db.execute('INSERT INTO habits VALUES(?,?) ON CONFLICT(id) DO UPDATE SET title=excluded.title', (habit_id, title))
            self.db.execute('INSERT OR IGNORE INTO occurrences(habit_id,day) VALUES(?,?)', (habit_id, day))

    def complete(self, habit_id, day, done, expected_version):
        self._day(day)
        if type(done) is not bool or type(expected_version) is not int or expected_version < 0:
            raise ValueError('invalid completion')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            row = self.db.execute('SELECT done,version FROM occurrences WHERE habit_id=? AND day=?', (habit_id, day)).fetchone()
            if row is None:
                raise KeyError('occurrence not found')
            if row == (int(done), expected_version + 1):
                return row[1]  # exact retry of an already applied update
            if row[1] != expected_version:
                raise ValueError('completion version conflict')
            version = expected_version + 1
            self.db.execute('UPDATE occurrences SET done=?,version=? WHERE habit_id=? AND day=?', (int(done), version, habit_id, day))
            return version

    @staticmethod
    def _day(value):
        if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
            raise ValueError('invalid day')

    def stats(self, zone, now=None):
        now = now or datetime.now(timezone.utc)
        if now.tzinfo is None:
            raise ValueError('timezone-aware observation required')
        local_day = now.astimezone(ZoneInfo(zone)).date()
        def counts(day):
            return self.db.execute('SELECT count(*),coalesce(sum(done),0) FROM occurrences WHERE day=?', (day.isoformat(),)).fetchone()
        total, done = counts(local_day)
        cursor = local_day if total and done == total else local_day - timedelta(days=1)
        streak = 0
        while streak < 36500:
            n, d = counts(cursor)
            if not n or d != n:
                break
            streak += 1
            cursor -= timedelta(days=1)
        return dict(schemaVersion=1, kind='waypoint.widget-stats', availability='ready',
                    observed_at=now.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z'),
                    date=local_day.isoformat(), timezone=zone, scheduled_total=total, done=done,
                    streak_days=streak, state='unknown' if not total else 'complete' if done == total else 'not_started' if not done else 'in_progress',
                    synthetic=False)
