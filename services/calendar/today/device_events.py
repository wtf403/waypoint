"""Parked Today Calendar lane; existing memory inbox only, no provider call.

Returns (summary, private event lane) for independently verified app-only
composition; never expose title/keys or private lane model-side. The caller
chooses this source explicitly, not as an automatic fallback from CalDAV,
iCloud Calendar, Cal.com, native widget or generic MCP authorization.
"""
from datetime import datetime,timedelta
from math import ceil
from zoneinfo import ZoneInfo
from snapshot_contract import EVENT,MAX_ROWS
from today_inbox import TodayInbox,VerifiedContext,READ,AUDIENCE,TTL_MS
from agenda import MAX_VISIBLE,_day,_instant,_utc,_text,_ready,_unavailable,_civil_day_remaining_ms

SOURCE="eventkit-device-calendar-v1"
COVERAGE="selected-device-query-only"

def _failure(reason="snapshot-unavailable"):
    return ({"source":SOURCE,"status":"unavailable"},_unavailable(reason))

def _stale():
    return ({"source":SOURCE,"status":"stale"},{"status":"stale"})

def _need(ok):
    if not ok:raise ValueError("unverified device event lane")

def read_device_events(*,inbox,context,now,time_zone):
    """One explicitly authorized, already uploaded memory snapshot; no
    challenge, device sync, provider request, persistence or scope creation.
    Current selected-device read is not proof of iCloud cloud completeness.
    Trust context/clock only from reviewed composition; never deserialize
    caller/tool parameters into VerifiedContext. This does not register any
    gateway or grant.
    """
    try:
        _need(type(inbox) is TodayInbox and type(context) is VerifiedContext and
              context.authenticated is True and context.request_bound is True and
              context.explicit_action is True and context.app_only is True and
              context.transport=="app" and context.device_ref is None and
              context.audience==AUDIENCE and context.scopes==frozenset({READ}) and
              type(context.expires_at) is int and type(now) is datetime and
              _text(time_zone,80))
        now=_utc(now)
        _need(0<context.expires_at-now.timestamp()<=300)
        zone=ZoneInfo(time_zone);today=now.astimezone(zone).date()
        # This is solely a local in-memory read; TodayInbox re-verifies exact
        # owner, independent grant/revision and app-only context internally.
        value=inbox.read(context=context)
        if value.get("status")=="stale":return _stale()
        if value.get("status")!="ready":
            return _failure("not-authorized" if value.get("reason")=="not-authorized" else "snapshot-unavailable")
        _need(set(value)=={"status","schemaVersion","source","coverage","day","timeZone","observedAt","expiresInMs","events"} and
              type(value["schemaVersion"]) is int and value["schemaVersion"]==1 and
              value["source"]==SOURCE and value["coverage"]==COVERAGE and
              value["day"]==today.isoformat() and value["timeZone"]==time_zone and
              type(value["expiresInMs"]) is int and 0<value["expiresInMs"]<=TTL_MS and
              type(value["events"]) is list and len(value["events"])<=MAX_ROWS)
        observed=_utc(_instant(value["observedAt"]))
        age=(now-observed).total_seconds()
        _need(-60<=age and observed.astimezone(zone).date()==today)
        # Never extend device/inbox TTL, current app context expiry, or
        # the selected home's civil day.
        ttl=min(value["expiresInMs"],TTL_MS-ceil(max(0,age)*1000),
                int((context.expires_at-now.timestamp())*1000),
                _civil_day_remaining_ms(now,zone))
        if ttl<=0:return _stale()
        seen=set();items=[]
        for r in value["events"]:
            _need(type(r) is dict and set(r)=={"key","title","allDay","start","end"} and
                  type(r["key"]) is str and EVENT.fullmatch(r["key"]) and r["key"] not in seen and
                  _text(r["title"],256) and type(r["allDay"]) is bool)
            seen.add(r["key"])
            if r["allDay"]:
                start,end=_day(r["start"]),_day(r["end"])
                _need(start<end)
                first,last=start,end-timedelta(days=1)
                order=(0,first.isoformat(),r["key"])
            else:
                _need(type(r["start"]) is str and r["start"].endswith("Z") and
                      type(r["end"]) is str and r["end"].endswith("Z"))
                start,end=_utc(_instant(r["start"])),_utc(_instant(r["end"]))
                _need(start<=end)
                first=start.astimezone(zone).date()
                last=(end-timedelta(microseconds=1) if end>start else end).astimezone(zone).date()
                order=(1,start,r["key"])
            _need(first<=today<=last)
            items.append((order,r|{"firstDay":first.isoformat(),"lastDay":last.isoformat()}))
        items.sort(key=lambda item:item[0])
        private=_ready(observed,ttl,COVERAGE,[r for _,r in items[:MAX_VISIBLE]],len(items)>MAX_VISIBLE)
        # Only source/status/count to model. Exact selected aliases, event
        # keys/titles and dates/time bounds stay in a reviewed app-private lane.
        summary={"source":SOURCE,"status":"ready","coverage":COVERAGE,
                 "eventCount":len(items),"displayCount":len(private["items"]),"truncated":private["truncated"]}
        return summary,private
    except (TypeError,ValueError,OverflowError,KeyError,AttributeError):
        return _failure("snapshot-unavailable")
