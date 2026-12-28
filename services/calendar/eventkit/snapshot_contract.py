"""Pure owner-bound device Calendar receipt; no route, key, session or storage.
The calling service must supply independently verified grant/current owner and
request-bound auth context. This module cannot establish authorization or
replay protection. Calendar device-query results do NOT prove iCloud sync.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
import json
import re
from zoneinfo import ZoneInfo

CONSENT = 'selected-eventkit-calendar-upload-v1'
SCOPE = 'waypoint.calendar.snapshot.write'  # reserved proposal; not registered
CAL = re.compile(r'cal-[a-f0-9]{64}\Z')
EVENT = re.compile(r'event-[a-f0-9]{64}\Z')
BINDING = re.compile(r'[a-f0-9]{32,64}\Z')
DAY = re.compile(r'\d{4}-\d{2}-\d{2}\Z')
UTC = re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z\Z')
MAX_BYTES = 262144
MAX_ROWS = 100
UNAVAILABLE = {'status':'unavailable','source':'eventkit-device-calendar-v1'}

@dataclass(frozen=True)
class DeviceCalendarGrant:
    consent: str
    owner_ref: str
    binding_id: str
    calendar_aliases: tuple[str,...]
    time_zone: str

@dataclass(frozen=True)
class VerifiedNativeCalendarContext:
    owner_ref: str
    scopes: frozenset[str]
    request_bound: bool

def _need(ok):
    if not ok: raise ValueError('Calendar snapshot unavailable')

def _text(value,limit):
    return type(value) is str and 0<len(value)<=limit and not any(ord(c)<32 or ord(c)==127 for c in value)

def _match(pattern,value):
    return type(value) is str and pattern.fullmatch(value) is not None

def _fields(value,keys):
    return type(value) is dict and set(value)==keys

def _unique(items):
    result={}
    for k,v in items:
        _need(k not in result)
        result[k]=v
    return result

def _day(value):
    _need(_match(DAY,value))
    result=date.fromisoformat(value)
    _need(result.isoformat()==value)
    return result

def _utc(value):
    _need(_match(UTC,value))
    return datetime.fromisoformat(value.replace('Z','+00:00'))

def _wall_midnight(civil,zone):
    naive=datetime.combine(civil,time.min)
    possibilities=set()
    for fold in (0,1):
        c=naive.replace(tzinfo=zone,fold=fold).astimezone(timezone.utc)
        if c.astimezone(zone).replace(tzinfo=None)==naive:possibilities.add(c)
    _need(len(possibilities)==1)
    return possibilities.pop()

def validate_snapshot(raw:bytes, grant:DeviceCalendarGrant, context:VerifiedNativeCalendarContext, now:datetime):
    """Return private, minimized device-local projection; never an MCP-ready
    provider result. Caller must handle one-use native request, storage, grant
    revocation, expiration and retention. No database or network side effects."""
    try:
        _need(type(raw) is bytes and 0<len(raw)<=MAX_BYTES and type(grant) is DeviceCalendarGrant
              and type(context) is VerifiedNativeCalendarContext and context.request_bound is True
              and type(context.scopes) is frozenset and SCOPE in context.scopes
              and _text(context.owner_ref,128) and context.owner_ref==grant.owner_ref
              and grant.consent==CONSENT and _match(BINDING,grant.binding_id))
        aliases=grant.calendar_aliases
        _need(type(aliases) is tuple and 0<len(aliases)<=16 and all(_match(CAL,a) for a in aliases)
              and tuple(sorted(set(aliases)))==aliases and _text(grant.time_zone,80))
        zone=ZoneInfo(grant.time_zone)
        obj=json.loads(raw,object_pairs_hook=_unique)
        _need(_fields(obj,{'schemaVersion','source','coverage','bindingID','calendarAliases','day','timeZone','observedAt','events'})
              and type(obj['schemaVersion']) is int and obj['schemaVersion']==1
              and obj['source']=='eventkit-device-calendar-v1' and obj['coverage']=='selected-device-query-only'
              and obj['bindingID']==grant.binding_id and obj['calendarAliases']==list(aliases)
              and obj['timeZone']==grant.time_zone and type(now) is datetime and now.utcoffset() is not None)
        observed=_utc(obj['observedAt'])
        # Conservative five-minute age and bounded 60s clock skew; same home
        # day is mandatory. This is observational freshness, NOT nonce replay.
        age=now.astimezone(timezone.utc)-observed
        civil=_day(obj['day']);end_day=civil+timedelta(days=7)
        _need(-timedelta(seconds=60)<=age<=timedelta(minutes=5)
              and observed.astimezone(zone).date()==civil and now.astimezone(zone).date()==civil)
        open_at=_wall_midnight(civil,zone);close_at=_wall_midnight(end_day,zone)
        _need(type(obj['events']) is list and len(obj['events'])<=MAX_ROWS)
        keys=set();rows=[]
        for row in obj['events']:
            _need(_fields(row,{'calendarAlias','eventAlias','title','allDay','start','end'})
                  and row['calendarAlias'] in aliases and _match(EVENT,row['eventAlias'])
                  and row['eventAlias'] not in keys and _text(row['title'],256)
                  and type(row['allDay']) is bool)
            if row['allDay']:
                start,end=_day(row['start']),_day(row['end'])
                _need(start<end and start<end_day and end>civil)
            else:
                start,end=_utc(row['start']),_utc(row['end'])
                _need(start<=end and start<close_at and (end>open_at or start==end>=open_at))
            keys.add(row['eventAlias'])
            rows.append(dict(row))
        # No claim that a device has synced all iCloud calendars. The client
        # will need an explicit source label and unknown-cloud-completeness
        # state; never convert an empty device query into "no iCloud events."
        return {'status':'validated-device-snapshot','schemaVersion':1,'source':obj['source'],
                'coverage':obj['coverage'],'day':obj['day'],'timeZone':obj['timeZone'],
                'observedAt':obj['observedAt'],'events':rows}
    except Exception:
        return dict(UNAVAILABLE)
