"""Pure, default-off Today supplement of an existing approved Cal.com board.

Cal.com busy periods are NOT calendar event rows. Bookings are account-host
appointments, not proof of membership in selected connected calendars. Never
produce the Apple/Calendar 'selected-calendar-window' coverage or event IDs.
No provider/network/credential, permission, route, storage or extra call.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from math import ceil
import re
from calcom_calendar import SCHEMA, MAX_BUSY, MAX_BOOKINGS, MAX_WINDOWS, MAX_MS, _instant, _local, _zone, _iso
from composition import SelectedGrant, VerifiedRequest, APP_SCOPE, approved_selection

@dataclass(frozen=True)
class AuthorizedBoard:
    # Construct only within the trusted app service after a current exact
    # BoundCalendarBoard read. Not a tool argument or client-supplied snapshot.
    grant: SelectedGrant = field(repr=False)
    read_started: datetime
    read_finished: datetime
    summary: dict = field(repr=False)
    private_board: dict = field(repr=False)

def _need(ok):
    if not ok: raise ValueError("Cal.com Today unavailable")

def _exact(value, fields):
    return type(value) is dict and set(value)==set(fields)

def _utc(value):
    _need(type(value) is datetime and value.utcoffset() is not None)
    return value.astimezone(timezone.utc)

def _board_instant(value):
    # Exact legacy board normalizes every instant to UTC milliseconds.
    _need(type(value) is str and re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z",value))
    return _instant(value)

def _safe_title(value):
    return (type(value) is str and 0<len(value)<=160 and
            not re.search(r"[\x00-\x1f\x7f]|@|https?://|\+\d[\d ()-]{7,}",value,re.I))

def _unavailable(reason):
    return {"status":"unavailable","reason":reason}

def project_calcom_today(*, time_zone, now, current_grant=None, verified_context=None,
                        observation=None, enabled=False):
    """Return a separate Today calendar-board supplement; do not concatenate
    into project_today.events or re-label busy as events. UI should render
    distinct Cal.com bookings / Busy blocks only after explicit enablement.
    Inputs are trusted internal current selection/context, not caller data.
    """
    fallback={"schemaVersion":1,"view":"today-calcom","calendarEvents":"not-provided"}
    try:
        zone=_zone(time_zone); now=_utc(now); day=now.astimezone(zone).date()
        fallback.update({"day":day.isoformat(),"timeZone":zone.key})
    except Exception:
        return {**fallback,"status":"unavailable"}
    def result(busy,bookings):
        return {**fallback,"busy":busy,"bookings":bookings}
    def denied(reason):
        return result(_unavailable(reason),_unavailable(reason))
    if enabled is not True: return denied("not-authorized")
    try:
        ctx=verified_context
        _need(type(ctx) is VerifiedRequest and ctx.verified_owner is True
              and ctx.app_only is True and ctx.request_bound is True
              and ctx.scopes==frozenset({APP_SCOPE}) and type(ctx.scopes) is frozenset
              and approved_selection(current_grant,ctx)
              and current_grant.provider.zone==zone.key
              and type(observation) is AuthorizedBoard and observation.grant==current_grant)
        start,finish=_utc(observation.read_started),_utc(observation.read_finished)
        _need(start<=finish<=now and (finish-start).total_seconds()<=6.5 and
              start.astimezone(zone).date()==day and finish.astimezone(zone).date()==day)
        elapsed=ceil((now-start).total_seconds()*1000)
        if elapsed>=MAX_MS: return result({"status":"stale"},{"status":"stale"})
        _need(observation.summary=={"schemaVersion":1,"view":"calendar","connection":"connected"})
        b=observation.private_board
        _need(_exact(b,{"schema","provider","range","coverage","calendars","busy","bookings","scheduleWindows","fetchedAt","expiresInMs"})
            and b["schema"]==SCHEMA and b["provider"]=="calcom"
            and b["range"]=={"fromDate":day.isoformat(),"toDateExclusive":(day+timedelta(days=7)).isoformat(),"timeZone":zone.key}
            and type(b["expiresInMs"]) is int and 0<b["expiresInMs"]<=MAX_MS
            and start-timedelta(milliseconds=1)<=_board_instant(b["fetchedAt"])<=finish
            and type(b["calendars"]) is list and len(b["calendars"])==len(current_grant.calendar_selection)
            and _exact(b["coverage"],{"calendars","busy","bookings","schedule"})
            and b["coverage"]["calendars"]=="complete"
            and b["coverage"]["busy"] in ("complete","partial","unavailable")
            and b["coverage"]["bookings"] in ("partial","unavailable")
            and b["coverage"]["schedule"] in ("complete","partial","unavailable")
            and type(b["scheduleWindows"]) is list and len(b["scheduleWindows"])<=MAX_WINDOWS)
        for i,row in enumerate(b["calendars"],1):
            _need(_exact(row,{"key","label","selected"}) and row["key"]==f"c{i}" and
                  row["selected"] is True and row["label"] in
                  {f"{p} calendar {i}" for p in ("Google","Outlook","Apple","ICS","Connected")})
        # Initial board TTL is relative to pre-read, minus measured transport
        # elapsed. Projector anchors to trusted read start conservatively and
        # never increases it by interpreting fetchedAt as a fresh read.
        ttl=min(MAX_MS,b["expiresInMs"])-elapsed
        if ttl<=0:return result({"status":"stale"},{"status":"stale"})
        lo=_local(day,"00:00",zone); hi=_local(day+timedelta(days=1),"00:00",zone)
        # A Today board must expire before the next selected home civil
        # day, regardless of sleep schedule or a short/long DST day.
        ttl=min(ttl,(hi-now)//timedelta(milliseconds=1))
        if ttl<=0:return result({"status":"stale"},{"status":"stale"})
        board_hi=_local(day+timedelta(days=7),"00:00",zone)
        def ready(items,coverage):
            return {"status":"ready","coverage":coverage,"observedAt":_iso(start),
                    "expiresInMs":ttl,"items":items}
        def lane(kind):
            # Preserve distinct unknowns; one provider lane failure does not
            # turn the other into a successful empty read.
            try:
                rows=b[kind]; state=b["coverage"][kind]
                cap=MAX_BOOKINGS if kind=="bookings" else MAX_BUSY
                _need(type(rows) is list and len(rows)<=cap)
                if state=="unavailable":
                    _need(not rows)
                    return _unavailable("provider-unavailable")
                out=[]
                for i,row in enumerate(rows,1):
                    if kind=="bookings":
                        _need(_exact(row,{"key","title","start","end","status"}) and row["key"]==f"k{i}"
                              and row["status"] in ("accepted","pending") and _safe_title(row["title"])
                              and (current_grant.provider.show_booking_titles or row["title"]=="Cal.com booking"))
                    else:
                        _need(_exact(row,{"key","start","end"}) and row["key"]==f"b{i}")
                    a,z=_board_instant(row["start"]),_board_instant(row["end"])
                    _need(a<z and a<board_hi and z>lo)
                    if kind=="busy":_need(lo<=a<z<=board_hi)
                    if a<hi and z>lo:
                        if kind=="bookings":
                            out.append({"key":f"calcom-booking-{i}","title":row["title"],
                                        "status":row["status"],"start":_iso(a),"end":_iso(z)})
                        else:
                            out.append({"key":f"calcom-busy-{i}","start":_iso(max(lo,a)),"end":_iso(min(hi,z))})
                out.sort(key=lambda row:(row["start"],row["end"],row["key"]))
                # Busy includes merged intervals, no event count or free-gap
                # guarantee. Bookings are always partial: padded start/end
                # provider filter is not true overlap and page cap exists.
                return ready(out,"account-host-bookings-partial" if kind=="bookings" else
                             "selected-busy-intervals-partial" if state=="partial" else "selected-busy-intervals-only")
            except Exception:
                return _unavailable("snapshot-unavailable")
        return result(lane("busy"),lane("bookings"))
    except Exception:
        return denied("snapshot-unavailable")
