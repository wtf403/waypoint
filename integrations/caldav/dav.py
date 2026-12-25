"""Bounded, conditional VTODO transport for a single configured Habits collection."""
import base64
from datetime import date, datetime
from urllib.error import HTTPError
from urllib.parse import urlsplit, urljoin, unquote
from urllib.request import Request, build_opener, HTTPRedirectHandler

import vobject
from dateutil.tz import tzutc
from defusedxml import ElementTree
from zoneinfo import ZoneInfo


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class HabitsCollection:
    def __init__(self, url, username, password, zone='UTC'):
        parsed = urlsplit(url)
        if parsed.username or parsed.password or parsed.query or parsed.fragment or not parsed.path.endswith('/'):
            raise ValueError('invalid collection URL')
        if parsed.scheme != 'https' and not (parsed.scheme == 'http' and parsed.hostname == '127.0.0.1'):
            raise ValueError('HTTPS or private loopback required')
        if ':' in username or not username or not password:
            raise ValueError('invalid account')
        self.url = url
        self.auth = 'Basic ' + base64.b64encode((username + ':' + password).encode()).decode()
        self.opener = build_opener(NoRedirect())
        self.paths = {}
        self.scanned = False
        self.zone = ZoneInfo(zone)

    def _request(self, url, method='GET', body=None, headers=None, limit=65536):
        values = {'Authorization': self.auth, **(headers or {})}
        try:
            with self.opener.open(Request(url, data=body, method=method, headers=values), timeout=10) as response:
                data = response.read(limit + 1)
                if len(data) > limit:
                    raise ValueError('CalDAV response too large')
                return response.status, response.headers, data
        except HTTPError as error:
            if error.code == 404:
                return 404, error.headers, b''
            raise RuntimeError('CalDAV request failed with status ' + str(error.code)) from None

    def request(self, uid, method='GET', body=None, headers=None):
        url = self.paths.get(uid)
        if url is None:
            if not uid.startswith('waypoint-') or len(uid) != 73 or any(c not in '0123456789abcdef' for c in uid[9:]):
                if self.scanned and method == 'GET':
                    return 404, {}, b''
                raise ValueError('invalid occurrence UID')
            url = self.url + uid + '.ics'
        return self._request(url, method, body, headers)

    @staticmethod
    def parse(body, etag, expected_uid=None, zone=None):
        if not etag or len(body) > 65536:
            raise ValueError('missing version or oversized occurrence')
        calendar = vobject.readOne(body.decode('utf-8'))
        todos = calendar.contents.get('vtodo', [])
        if len(todos) != 1 or calendar.contents.get('vevent'):
            raise ValueError('expected one task')
        todo = todos[0]
        uid = todo.uid.value
        if not isinstance(uid, str) or not 1 <= len(uid) <= 512 or (expected_uid is not None and uid != expected_uid):
            raise ValueError('invalid occurrence UID')
        if any(k in todo.contents for k in ('rrule', 'rdate', 'recurrence-id', 'exdate')):
            raise ValueError('recurring tasks need occurrence expansion')
        state = todo.status.value if 'status' in todo.contents else 'NEEDS-ACTION'
        if state not in ('NEEDS-ACTION', 'IN-PROCESS', 'COMPLETED'):
            raise ValueError('unsupported task state')
        due = todo.due.value if 'due' in todo.contents else None
        if isinstance(due, datetime):
            # Timed reminders keep their original time/alarm on the DAV side;
            # only their owner-local calendar date contributes to progress.
            due = due.astimezone(zone or ZoneInfo('UTC')).date() if due.tzinfo else due.date()
        if due is not None and type(due) is not date:
            raise ValueError('expected an all-day or undated task')
        title = todo.summary.value if 'summary' in todo.contents else ''
        if not isinstance(title, str) or not title.strip() or len(title) > 256:
            raise ValueError('invalid task title')
        return dict(uid=uid, title=title, done=state == 'COMPLETED', etag=etag,
                    day=due.isoformat() if due else None)

    def list(self):
        """Discover tasks only inside this collection; never follow a remote href elsewhere."""
        body = b'''<C:calendar-query xmlns:D="DAV:" xmlns:C="urn:ietf:params:xml:ns:caldav"><D:prop><D:getetag/><C:calendar-data/></D:prop><C:filter><C:comp-filter name="VCALENDAR"><C:comp-filter name="VTODO"/></C:comp-filter></C:filter></C:calendar-query>'''
        status, _, data = self._request(self.url, 'REPORT', body,
                                       {'Content-Type': 'application/xml', 'Depth': '1'}, limit=2 * 1024 * 1024)
        if status != 207:
            raise RuntimeError('CalDAV inventory unavailable')
        root = ElementTree.fromstring(data)
        responses = root.findall('{DAV:}response')
        if len(responses) > 4096:
            raise ValueError('CalDAV task limit exceeded')
        records, paths, skipped = {}, {}, 0
        origin = urlsplit(self.url)
        for response in responses:
            href = response.findtext('{DAV:}href')
            if not href:
                raise ValueError('missing CalDAV href')
            url = urljoin(self.url, href)
            parsed = urlsplit(url)
            relative = unquote(parsed.path)[len(unquote(origin.path)):]
            if ((parsed.scheme, parsed.netloc) != (origin.scheme, origin.netloc)
                    or parsed.query or parsed.fragment
                    or not unquote(parsed.path).startswith(unquote(origin.path))
                    or not relative or '/' in relative or relative in ('.', '..')
                    or any(ord(c) < 32 for c in relative)):
                raise ValueError('CalDAV href outside configured collection')
            successful = [p for p in response.findall('{DAV:}propstat')
                          if (p.findtext('{DAV:}status') or '').split()[1:2] == ['200']]
            if len(successful) != 1:
                skipped += 1
                continue
            prop = successful[0].find('{DAV:}prop')
            text = prop.findtext('{urn:ietf:params:xml:ns:caldav}calendar-data')
            etag = prop.findtext('{DAV:}getetag')
            try:
                item = self.parse((text or '').encode(), etag, zone=self.zone)
            except (ValueError, AttributeError, vobject.base.ParseError):
                skipped += 1
                continue
            uid = item['uid']
            if uid in records:
                raise ValueError('duplicate CalDAV task UID')
            records[uid], paths[uid] = item, url
        self.paths, self.scanned = paths, True
        return records, skipped

    def read(self, uid):
        status, headers, body = self.request(uid)
        if status == 404:
            return None
        if status != 200 or not headers.get('ETag'):
            raise ValueError('missing CalDAV version')
        return self.parse(body, headers['ETag'], uid, self.zone)

    def put(self, uid, row, etag):
        if etag is None:
            calendar = vobject.iCalendar()
            todo = calendar.add('vtodo')
            todo.add('uid').value = uid
            todo.add('dtstamp').value = datetime.now(tzutc())
            todo.add('due').value = date.fromisoformat(row['day'])
            todo.add('summary').value = row['title']
        else:
            status, current_headers, body = self.request(uid)
            if status != 200 or current_headers.get('ETag') != etag:
                raise RuntimeError('CalDAV occurrence changed before update')
            calendar = vobject.readOne(body.decode('utf-8'))
            todos = calendar.contents.get('vtodo', [])
            if len(todos) != 1 or todos[0].uid.value != uid:
                raise ValueError('mismatched remote occurrence')
            todo = todos[0]
            if 'title' in row:
                todo.contents.pop('summary', None)
                todo.add('summary').value = row['title']
        # Preserve notes, alarms and other client-owned properties on completion.
        for key in ('status', 'completed', 'percent-complete'):
            todo.contents.pop(key, None)
        todo.add('status').value = 'COMPLETED' if row['done'] else 'NEEDS-ACTION'
        todo.add('percent-complete').value = '100' if row['done'] else '0'
        if row['done']:
            todo.add('completed').value = datetime.now(tzutc())
        headers = {'Content-Type': 'text/calendar; charset=utf-8'}
        headers['If-None-Match' if etag is None else 'If-Match'] = '*' if etag is None else etag
        status, response_headers, _ = self.request(uid, 'PUT', calendar.serialize().encode(), headers)
        if status not in (201, 204):
            raise RuntimeError('CalDAV update was not acknowledged')
        version = response_headers.get('ETag')
        if version:
            return version
        # Some DAV servers omit ETag on PUT; obtain its current representation.
        current = self.read(uid)
        if current is None or current['done'] != row['done'] or current['day'] != row['day']:
            raise RuntimeError('CalDAV update changed before acknowledgment')
        return current['etag']
