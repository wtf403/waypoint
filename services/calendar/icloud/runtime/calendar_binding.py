"""Owner-selected iCloud Calendar read projection; no connector creation or auth."""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Awaitable, Callable
from zoneinfo import ZoneInfo

CONSENT = 'selected-icloud-calendar-event-read-v1'
PROVIDER = 'icloud-calendar'
MAX_CALENDARS = 16
MAX_OCCURRENCES = 100  # exact official search_events limit
MAX_VISIBLE = 30       # current Waypoint Calendar wire limit
MAX_SAFE_INTEGER = (1 << 53) - 1
_DAY = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}\Z')
_TIME = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})?\Z')
_BINDING = re.compile(r'[a-f0-9]{32,64}\Z')


@dataclass(frozen=True)
class CalendarGrant:
    # Server composition supplies this only after separate exact owner consent.
    # Provider authorization is not established by constructing this object.
    consent: str
    binding_id: str
    calendar_ids: tuple[str, ...]
    time_zone: str


@dataclass(frozen=True)
class AuthorizedCalendarSearch:
    # A trusted, separately authorized private connector transport is required.
    # read receives the exact fixed search_events argument object, and returns
    # structured content only, raising on connector error/incomplete results.
    provider: str
    binding_id: str
    read: Callable[[dict], Awaitable[dict]]


def _need(ok):
    if not ok:
        raise ValueError('Calendar view unavailable')


def _text(value, limit):
    return (type(value) is str and 0 < len(value) <= limit
            and not any(ord(c) < 32 or ord(c) == 127 for c in value))


def _zone(value):
    _need(_text(value, 80))
    return ZoneInfo(value)


def grant_valid(grant):
    if type(grant) is not CalendarGrant:
        return False
    try:
        _need(grant.consent == CONSENT and type(grant.binding_id) is str and _BINDING.fullmatch(grant.binding_id))
        ids = grant.calendar_ids
        _need(type(ids) is tuple and 0 < len(ids) <= MAX_CALENDARS and all(_text(v, 1024) for v in ids) and len(set(ids)) == len(ids))
        _zone(grant.time_zone)
        return True
    except Exception:
        return False


def _utc(value):
    return value.astimezone(timezone.utc)


def _rfc3339(value):
    return _utc(value).isoformat().replace('+00:00', 'Z')


def _day(value):
    _need(type(value) is str and _DAY.fullmatch(value))
    return date.fromisoformat(value)


def _wall(naive, zone):
    # Reject nonexistent spring-forward times and ambiguous repeated fall-back
    # times; never choose one of two possible instants without evidence.
    possibilities = set()
    for fold in (0, 1):
        candidate = naive.replace(tzinfo=zone, fold=fold)
        utc = _utc(candidate)
        if utc.astimezone(zone).replace(tzinfo=None) == naive:
            possibilities.add(utc)
    _need(len(possibilities) == 1)
    return possibilities.pop()


def _instant(value, zone_name):
    _need(type(value) is str and _TIME.fullmatch(value))
    # RFC3339 -00:00 is an unknown offset, not UTC evidence.
    _need(not value.endswith('-00:00'))
    timestamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if zone_name is not None:
        _zone(zone_name)
    if timestamp.utcoffset() is None:
        _need(zone_name is not None)
        return _wall(timestamp, _zone(zone_name))
    return _utc(timestamp)


def _window(day, zone):
    end_day = day + timedelta(days=7)
    start = _wall(datetime.combine(day, time.min), zone)
    end = _wall(datetime.combine(end_day, time.min), zone)
    _need(start < end)
    return start, end, end_day


def _bounds(value):
    _need(type(value) is dict and set(value) <= {'date', 'date_time', 'time_zone'})
    civil = value.get('date')
    instant = value.get('date_time')
    zone = value.get('time_zone')
    _need((civil is None) != (instant is None))
    if civil is not None:
        # Connector's all-day date is floating and end is exclusive. Never
        # apply an offset to a civil date or infer a midnight timestamp.
        if zone is not None:
            _zone(zone)
        return True, _day(civil)
    return False, _instant(instant, zone)


def _digest(values):
    raw = json.dumps(values, ensure_ascii=True, separators=(',', ':')).encode()
    return hashlib.sha256(raw).digest()


def project_calendar(response, grant, day):
    """Validate a complete trusted connector response; never return false emptiness."""
    unavailable = {'status': 'unavailable', 'view': 'calendar'}
    try:
        _need(grant_valid(grant) and type(day) is date)
        # The connector errors on incomplete search. has_more means the exact
        # selected seven-day search was incomplete; no partial result is ready.
        _need(type(response) is dict and set(response) == {'events', 'has_more'}
              and response['has_more'] is False and type(response['events']) is list
              and len(response['events']) <= MAX_OCCURRENCES)
        zone = _zone(grant.time_zone)
        start_window, end_window, end_day = _window(day, zone)
        ids, keys, items = {}, set(), []
        for event in response['events']:
            _need(type(event) is dict and {'calendar_id', 'event_id', 'uid', 'instance_id', 'recurring',
                  'title', 'start', 'end', 'status'} <= set(event))
            cal, uid = event['calendar_id'], event['uid']
            _need(type(cal) is str and cal in grant.calendar_ids and _text(uid, 1024) and _text(event['event_id'], 1024))
            recurring, occurrence = event['recurring'], event['instance_id']
            _need(type(recurring) is bool and (_text(occurrence, 1024) if recurring else occurrence is None))
            status = event['status']
            _need(status is None or status in ('CONFIRMED', 'TENTATIVE', 'CANCELLED'))
            # Derive opaque per-binding IDs; never expose iCloud identifiers,
            # account, original recurrence identifier, notes, links or attendees.
            event_key = _digest([grant.binding_id, cal, uid])
            numeric_id = int.from_bytes(event_key[:8], 'big') % MAX_SAFE_INTEGER + 1
            _need(ids.setdefault(numeric_id, event_key) == event_key)
            recurrence_id = _digest([grant.binding_id, cal, uid, occurrence]).hex() if recurring else None
            key = json.dumps(['event', numeric_id, recurrence_id], separators=(',', ':'))
            _need(key not in keys)
            keys.add(key)
            all_day, start = _bounds(event['start'])
            end_is_day, end = _bounds(event['end'])
            _need(all_day == end_is_day)
            if all_day:
                _need(start < end and start < end_day and end > day)
                start_text, end_text = start.isoformat(), end.isoformat()
                start_home, end_home = start_text, end_text
                sort_time = _wall(datetime.combine(start, time.min), zone)
            else:
                _need(start <= end and start < end_window and (end > start_window or start == end >= start_window))
                start_text, end_text = _rfc3339(start), _rfc3339(end)
                start_home, end_home = start.astimezone(zone).isoformat(), end.astimezone(zone).isoformat()
                sort_time = start
            if status == 'CANCELLED':
                continue  # explicit cancellation is not an upcoming event
            title = event['title']
            if title is None or title == '':
                title = 'Untitled event'  # provider explicitly returned no title
            _need(_text(title, 256))
            row = {'id': numeric_id, 'kind': 'event', 'recurrenceId': recurrence_id, 'key': key,
                   'title': title, 'allDay': all_day, 'start': start_text, 'end': end_text,
                   'startHome': start_home, 'endHome': end_home}
            items.append((sort_time, key, row))
        items.sort(key=lambda x: (x[0], x[1]))
        return {'status': 'ready', 'schemaVersion': 1, 'view': 'calendar', 'day': day.isoformat(), 'timeZone': grant.time_zone,
                'data': {'items': [x[2] for x in items[:MAX_VISIBLE]], 'truncated': len(items) > MAX_VISIBLE}}
    except Exception:
        return unavailable


class SelectedCalendarReader:
    def __init__(self, authorized_search, grant, *, clock=lambda: datetime.now(timezone.utc)):
        _need(grant_valid(grant) and type(authorized_search) is AuthorizedCalendarSearch
              and authorized_search.provider == PROVIDER and authorized_search.binding_id == grant.binding_id
              and callable(authorized_search.read))
        self._search = authorized_search.read
        self._grant = grant
        self._clock = clock

    async def read(self):
        unavailable = {'status': 'unavailable', 'view': 'calendar'}
        try:
            zone = _zone(self._grant.time_zone)
            time_start = self._clock()
            _need(isinstance(time_start, datetime) and time_start.utcoffset() is not None)
            day = time_start.astimezone(zone).date()
            start, end, _ = _window(day, zone)
            # Exact calendar selection required. No list, mutation, details,
            # attachment, arbitrary tool/URL/credential or caller-supplied range.
            response = await asyncio.wait_for(self._search({
                'calendar_ids': list(self._grant.calendar_ids), 'start_time': _rfc3339(start),
                'end_time': _rfc3339(end), 'time_zone': self._grant.time_zone, 'limit': MAX_OCCURRENCES,
            }), timeout=5)
            time_end = self._clock()
            _need(isinstance(time_end, datetime) and time_end.utcoffset() is not None
                  and timedelta(0) <= _utc(time_end) - _utc(time_start) <= timedelta(seconds=5)
                  and time_end.astimezone(zone).date() == day)
            return project_calendar(response, self._grant, day)
        except Exception:
            return unavailable
