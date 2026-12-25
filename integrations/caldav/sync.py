"""Two-way task discovery, titles and completion with persistent DAV identity.

Missing remote records are conflicts, never permission to erase progress history.
Network writes use ETags; local writes compare the title and occurrence version.
"""
from datetime import datetime, timezone
import hashlib


def occurrence_uid(habit_id, day):
    return 'waypoint-' + hashlib.sha256((habit_id + '\0' + day).encode()).hexdigest()


def reconcile(store, remote, import_day=None):
    import_day = import_day or datetime.now(timezone.utc).date().isoformat()
    store._day(import_day)
    store.db.executescript('''CREATE TABLE IF NOT EXISTS caldav_sync(
      habit_id TEXT NOT NULL, day TEXT NOT NULL, done INTEGER NOT NULL,
      local_version INTEGER NOT NULL, etag TEXT NOT NULL,
      PRIMARY KEY(habit_id,day));
      CREATE TABLE IF NOT EXISTS caldav_links(
      habit_id TEXT NOT NULL, day TEXT NOT NULL, remote_uid TEXT NOT NULL UNIQUE,
      PRIMARY KEY(habit_id,day));''')
    if 'title' not in {r[1] for r in store.db.execute('PRAGMA table_info(caldav_sync)')}:
        store.db.execute('ALTER TABLE caldav_sync ADD COLUMN title TEXT')
        store.db.commit()
    inventory, skipped = remote.list()
    counts = dict(created=0, imported=0, pulled=0, pushed=0, unchanged=0,
                  conflicts=0, unsupported=skipped)
    linked = {r[0] for r in store.db.execute('SELECT remote_uid FROM caldav_links')}
    # Keep the original UID and href. Never merge tasks by their titles.
    for uid, item in inventory.items():
        if uid in linked or uid.startswith('waypoint-'):
            continue
        habit_id = 'reminders-' + hashlib.sha256(uid.encode()).hexdigest()
        day = item['day'] or import_day
        store._day(day)
        with store.db:
            store.db.execute('BEGIN IMMEDIATE')
            if store.db.execute('SELECT 1 FROM habits WHERE id=?', (habit_id,)).fetchone():
                counts['conflicts'] += 1
                continue
            store.db.execute('INSERT INTO habits VALUES(?,?)', (habit_id, item['title']))
            store.db.execute('INSERT INTO occurrences(habit_id,day,done) VALUES(?,?,?)',
                             (habit_id, day, int(item['done'])))
            store.db.execute('INSERT INTO caldav_links VALUES(?,?,?)', (habit_id, day, uid))
            store.db.execute('INSERT INTO caldav_sync(habit_id,day,done,local_version,etag,title) VALUES(?,?,?,?,?,?)',
                             (habit_id, day, int(item['done']), 0, item['etag'], item['title']))
        counts['imported'] += 1
    rows = store.db.execute('''SELECT o.habit_id,h.title,o.day,o.done,o.version
      FROM occurrences o JOIN habits h ON h.id=o.habit_id ORDER BY o.day,o.habit_id''').fetchall()
    if len(rows) > 4096:
        raise ValueError('sync occurrence limit exceeded')
    for habit_id, title, day, done, version in rows:
        link = store.db.execute('SELECT remote_uid FROM caldav_links WHERE habit_id=? AND day=?', (habit_id, day)).fetchone()
        uid = link[0] if link else occurrence_uid(habit_id, day)
        baseline = store.db.execute('SELECT done,local_version,etag,title FROM caldav_sync WHERE habit_id=? AND day=?', (habit_id, day)).fetchone()
        current = remote.read(uid)
        if current is not None and current['day'] != day and not (link and current['day'] is None):
            counts['conflicts'] += 1
            continue
        row = dict(habit_id=habit_id, title=title, day=day, done=bool(done))
        if baseline is None:
            if current is not None:
                counts['conflicts'] += 1
                continue
            etag = remote.put(uid, row, None)
            outcome = 'created'
        else:
            if current is None:
                counts['conflicts'] += 1
                continue
            old_done, old_version, old_etag, old_title = baseline
            old_title = title if old_title is None else old_title
            local_title_changed = title != old_title
            remote_title_changed = current['title'] != old_title
            if local_title_changed and remote_title_changed and title != current['title']:
                counts['conflicts'] += 1
                continue
            merged_title = title if local_title_changed else current['title']
            local_done_changed = version != old_version
            remote_done_changed = current['done'] != bool(old_done)
            if local_done_changed and remote_done_changed and bool(done) != current['done']:
                counts['conflicts'] += 1
                continue
            merged_done = bool(done) if local_done_changed else current['done']
            pulled = merged_title != title or merged_done != bool(done)
            if pulled:
                with store.db:
                    store.db.execute('BEGIN IMMEDIATE')
                    latest = store.db.execute('''SELECT h.title,o.done,o.version FROM occurrences o
                      JOIN habits h ON h.id=o.habit_id WHERE habit_id=? AND day=?''', (habit_id, day)).fetchone()
                    if latest != (title, done, version):
                        counts['conflicts'] += 1
                        continue
                    if merged_title != title:
                        store.db.execute('UPDATE habits SET title=? WHERE id=?', (merged_title, habit_id))
                    if merged_done != bool(done):
                        version += 1
                        store.db.execute('UPDATE occurrences SET done=?,version=? WHERE habit_id=? AND day=?',
                                         (int(merged_done), version, habit_id, day))
                title, done = merged_title, int(merged_done)
            push = merged_title != current['title'] or merged_done != current['done']
            if push:
                row.update(title=merged_title, done=merged_done)
                etag = remote.put(uid, row, current['etag'])
            else:
                etag = current['etag']
            outcome = 'pushed' if push else 'pulled' if pulled else 'unchanged'
        # Never acknowledge dashboard edits that happened during network IO.
        with store.db:
            store.db.execute('BEGIN IMMEDIATE')
            latest = store.db.execute('''SELECT h.title,o.done,o.version FROM occurrences o
              JOIN habits h ON h.id=o.habit_id WHERE habit_id=? AND day=?''', (habit_id, day)).fetchone()
            if latest != (title, done, version):
                counts['conflicts'] += 1
                continue
            store.db.execute('''INSERT INTO caldav_sync(habit_id,day,done,local_version,etag,title)
              VALUES(?,?,?,?,?,?) ON CONFLICT(habit_id,day) DO UPDATE SET done=excluded.done,
              local_version=excluded.local_version,etag=excluded.etag,title=excluded.title''',
                             (habit_id, day, done, version, etag, title))
        counts[outcome] += 1
    return counts
