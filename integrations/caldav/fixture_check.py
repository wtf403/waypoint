"""Temporary CalDAV Habits collection: no personal records or account credentials."""
import base64
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

import bcrypt
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from runtime.progress_store import ProgressStore
from dav import HabitsCollection
from sync import reconcile, occurrence_uid


def check():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        (root / 'users').write_bytes(b'fixture:' + bcrypt.hashpw(b'fictional-only', bcrypt.gensalt()) + b'\n')
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            port = listener.getsockname()[1]
        template = Path(__file__).with_name('config').read_text()
        template = template.replace('127.0.0.1:31127', f'127.0.0.1:{port}')
        template = template.replace('/run/credentials/waypoint-caldav.service/users', str(root / 'users'))
        template = template.replace('/var/lib/waypoint-caldav/collections', str(root / 'collections'))
        (root / 'config').write_text(template)
        process = subprocess.Popen([sys.executable, '-m', 'radicale', '--config', str(root / 'config')],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        origin = f'http://127.0.0.1:{port}'
        authorization = 'Basic ' + base64.b64encode(b'fixture:fictional-only').decode()

        def request(path, method='GET', body=None, authenticated=True, headers=None):
            values = dict(headers or {})
            if authenticated:
                values['Authorization'] = authorization
            try:
                with urlopen(Request(origin + path, data=body, headers=values, method=method), timeout=5) as response:
                    return response.status, response.headers, response.read()
            except HTTPError as error:
                return error.code, error.headers, error.read()

        try:
            for _ in range(50):
                if process.poll() is not None:
                    raise RuntimeError('CalDAV fixture exited during startup')
                try:
                    status, _, _ = request('/fixture/', method='PROPFIND', authenticated=False)
                    if status == 401:
                        break
                except URLError:
                    pass
                time.sleep(.1)
            else:
                raise RuntimeError('CalDAV fixture did not become ready')
            body = b'''<?xml version="1.0"?><C:mkcalendar xmlns:D="DAV:" xmlns:C="urn:ietf:params:xml:ns:caldav"><D:set><D:prop><D:displayname>Habits</D:displayname><C:supported-calendar-component-set><C:comp name="VTODO"/></C:supported-calendar-component-set></D:prop></D:set></C:mkcalendar>'''
            assert request('/fixture/habits/', 'MKCALENDAR', body, headers={'Content-Type': 'application/xml'})[0] == 201
            todo = b'BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Waypoint//Fixture//EN\r\nBEGIN:VTODO\r\nUID:fictional-occurrence\r\nDTSTAMP:20261225T120000Z\r\nDUE;VALUE=DATE:20261225\r\nSUMMARY:Fictional habit\r\nSTATUS:NEEDS-ACTION\r\nEND:VTODO\r\nEND:VCALENDAR\r\n'
            path = '/fixture/habits/fictional.ics'
            status, _, _ = request(path, 'PUT', todo, headers={'Content-Type': 'text/calendar', 'If-None-Match': '*'})
            assert status == 201, status
            status, headers, stored = request(path)
            assert status == 200 and b'Fictional habit' in stored
            completed = todo.replace(b'NEEDS-ACTION', b'COMPLETED')
            assert request(path, 'PUT', completed, headers={'Content-Type': 'text/calendar', 'If-Match': headers['ETag']})[0] == 204
            assert request(path, 'PUT', todo, headers={'Content-Type': 'text/calendar', 'If-Match': headers['ETag']})[0] == 412
            assert request('/another-owner/habits/', method='PROPFIND')[0] == 403
            assert request(path, 'DELETE')[0] == 200
            store = ProgressStore(root / 'progress.sqlite')
            collection = HabitsCollection(origin + '/fixture/habits/', 'fixture', 'fictional-only')
            try:
                store.schedule('fictional-habit', 'Fixture sync habit', '2026-12-25')
                assert reconcile(store, collection)['created'] == 1
                uid = occurrence_uid('fictional-habit', '2026-12-25')
                path = '/fixture/habits/' + uid + '.ics'
                _, headers, stored = request(path)
                decorated = stored.replace(b'END:VTODO', b'DESCRIPTION:Keep this note\r\nX-WAYPOINT-FIXTURE:preserved\r\nEND:VTODO')
                assert request(path, 'PUT', decorated, headers={'Content-Type': 'text/calendar', 'If-Match': headers['ETag']})[0] == 204
                remote = collection.read(uid)
                collection.put(uid, dict(title='Fixture sync habit', day='2026-12-25', done=True), remote['etag'])
                assert reconcile(store, collection)['pulled'] == 1
                assert store.day('2026-12-25')[0]['done'] is True
                store.complete('fictional-habit', '2026-12-25', False, 1)
                assert reconcile(store, collection)['pushed'] == 1
                assert collection.read(uid)['done'] is False
                _, _, stored = request(path)
                assert b'DESCRIPTION:Keep this note' in stored
                assert b'X-WAYPOINT-FIXTURE:preserved' in stored
                assert reconcile(store, collection)['unchanged'] == 1
                assert request('/fixture/habits/' + uid + '.ics', 'DELETE')[0] == 200
                assert reconcile(store, collection)['conflicts'] == 1
                assert store.day('2026-12-25')[0]['version'] == 2
                # Tasks authored by a Reminders client keep their original UID/href.
                client_path = '/fixture/habits/apple-generated-name.ics'
                client_todo = todo.replace(b'fictional-occurrence', b'apple-client-task-uid').replace(b'Fictional habit', b'Created in Reminders')
                assert request(client_path, 'PUT', client_todo, headers={'Content-Type': 'text/calendar', 'If-None-Match': '*'})[0] == 201
                assert reconcile(store, collection)['imported'] == 1
                imported = next(r for r in store.day('2026-12-25') if r['title'] == 'Created in Reminders')
                assert reconcile(store, collection)['imported'] == 0
                _, headers, stored = request(client_path)
                renamed = stored.replace(b'Created in Reminders', b'Renamed in Reminders').replace(b'NEEDS-ACTION', b'COMPLETED')
                assert request(client_path, 'PUT', renamed, headers={'Content-Type': 'text/calendar', 'If-Match': headers['ETag']})[0] == 204
                assert reconcile(store, collection)['pulled'] == 1
                imported = next(r for r in store.day('2026-12-25') if r['id'] == imported['id'])
                assert imported['title'] == 'Renamed in Reminders' and imported['done']
                store.schedule(imported['id'], 'Renamed in Waypoint', '2026-12-25')
                store.complete(imported['id'], '2026-12-25', False, imported['version'])
                assert reconcile(store, collection)['pushed'] == 1
                _, _, stored = request(client_path)
                assert b'Renamed in Waypoint' in stored and b'NEEDS-ACTION' in stored
                # Simultaneous conflicting title edits must remain unresolved.
                store.schedule(imported['id'], 'Local conflicting title', '2026-12-25')
                _, headers, stored = request(client_path)
                changed = stored.replace(b'Renamed in Waypoint', b'Remote conflicting title')
                assert request(client_path, 'PUT', changed, headers={'Content-Type': 'text/calendar', 'If-Match': headers['ETag']})[0] == 204
                assert reconcile(store, collection)['conflicts'] == 2  # deleted task plus title conflict
                assert next(r for r in store.day('2026-12-25') if r['id'] == imported['id'])['title'] == 'Local conflicting title'
                # Undated tasks are scheduled once on their first import date.
                undated = client_todo.replace(b'apple-client-task-uid', b'undated-task').replace(b'DUE;VALUE=DATE:20261225\r\n', b'')
                assert request('/fixture/habits/undated.ics', 'PUT', undated, headers={'Content-Type': 'text/calendar'})[0] == 201
                assert reconcile(store, collection, '2026-12-26')['imported'] == 1
                assert len(store.day('2026-12-26')) == 1
                assert reconcile(store, collection, '2026-12-27')['imported'] == 0
                assert not store.day('2026-12-27')
            finally:
                store.close()
            print('PASS authenticated Habits VTODO collection, completion update, ETag conflict and other-owner denial')
            print('PASS Waypoint → CalDAV creation, CalDAV → Waypoint completion, reverse completion, retry and deletion conflict')
            print('PASS Reminders task import, two-way rename/completion, title conflict, undated import identity and notes preservation')
        finally:
            process.terminate()
            process.wait(timeout=10)


if __name__ == '__main__':
    check()
