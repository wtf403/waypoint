"""Inert, read-only calendar board adapter. No network client or credentials.

An approved service must inject authenticated owner, enrolled Cal grant and a
bounded credential-vault-backed GET transport. Never forward a host token.
"""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Callable, Protocol
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import json
import re
import time as clock

SCHEMA = "waypoint.calendar-board.v1"
SCOPES = frozenset({"APPS_READ", "BOOKING_READ", "SCHEDULE_READ", "PROFILE_READ"})
ORIGIN = "https://api.cal.com"
ENDPOINTS = {
    "/v2/me": None, "/v2/calendars": None, "/v2/calendars/busy-times": None,
    "/v2/bookings": "2026-05-01", "/v2/schedules/default": "2024-06-11",
}
UTC = timezone.utc
MAX_BYTES = 256 * 1024
MAX_CALENDARS, MAX_BUSY, MAX_BOOKINGS, MAX_WINDOWS = 24, 100, 48, 24
MAX_SELECTED, MAX_PAGES, PAGE_SIZE = 8, 3, 50
MAX_MS = 300000

@dataclass(frozen=True)
class Grant:
    owner: str                  # verified Waypoint identity, never tool input
    cal_account_id: int          # previously enrolled via separate Cal OAuth
    revision: str               # vault-side grant identity
    scopes: frozenset[str]       # exact effective grant
    zone: str                    # approved IANA home zone
    show_booking_titles: bool = False # explicit private UI consent, separate from read scope

class Transport(Protocol):
    def __call__(self, grant: Grant, url: str, query: tuple[tuple[str, str], ...],
                 headers: dict[str, str], timeout: float) -> tuple[int, bytes]:
        """Only GET; vault selects exact grant. No redirects; TLS; bounded read."""

class ProviderError(Exception): pass
class Reauthorize(Exception): pass
class Unavailable(Exception): pass

def _unique(pairs):
    d = {}
    for k, v in pairs:
        if k in d: raise ProviderError()
        d[k] = v
    return d

def _bad_const(_): raise ProviderError()

def _int(x): return type(x) is int and x > 0

def _text(x, limit):
    return isinstance(x, str) and 0 < len(x) <= limit and not re.search(r"[\x00-\x1f\x7f]", x)

def _instant(x):
    if not isinstance(x, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})", x):
        raise ProviderError()
    try: return datetime.fromisoformat(x.replace("Z","+00:00")).astimezone(UTC)
    except (ValueError, OverflowError): raise ProviderError() from None

def _iso(x):
    return x.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00","Z")

def _civil(x):
    try:
        if not isinstance(x, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", x): raise ValueError()
        return date.fromisoformat(x)
    except ValueError: raise ProviderError() from None

def _zone(x):
    try:
        if not _text(x,80): raise ValueError()
        return ZoneInfo(x)
    except (ValueError, ZoneInfoNotFoundError): raise ProviderError() from None

def _local(day, hhmm, zone):
    # Don't invent a wall-clock instant at DST gaps or folds.
    if not isinstance(hhmm,str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", hhmm):
        raise ProviderError()
    naive = datetime.combine(day,time.fromisoformat(hhmm))
    possibilities = {naive.replace(tzinfo=zone,fold=f).astimezone(UTC) for f in (0,1)}
    valid = [x for x in possibilities if x.astimezone(zone).replace(tzinfo=None)==naive]
    if len(valid)!=1: raise ProviderError()
    return valid[0]

def _items(x, cap):
    if not isinstance(x,list): raise ProviderError()
    return x[:cap], len(x)>cap

def _clip(a,b,lo,hi):
    if b <= a: raise ProviderError()
    return (max(a,lo),min(b,hi)) if a<hi and b>lo else None

def _connection(state):
    return {"schemaVersion":1,"view":"calendar","connection":state}

def _wire(coverage, calendars, busy, bookings, windows, day, zone, now, elapsed_ms):
    # Private UI payload, not model text. No raw IDs, provider response,
    # email, contacts, URLs, descriptions, or auth material.
    return {"schema":SCHEMA,"provider":"calcom","range":{
              "fromDate":day.isoformat(),"toDateExclusive":(day+timedelta(days=7)).isoformat(),
              "timeZone":zone.key},
            "coverage":coverage,"calendars":calendars,"busy":busy,"bookings":bookings,
            "scheduleWindows":windows,"fetchedAt":_iso(now),
            "expiresInMs": max(1, MAX_MS-elapsed_ms)}

class CalendarBoard:
    def __init__(self, *, resolve_grant: Callable[[str], Grant|None],
                 still_current: Callable[[Grant], bool], transport: Transport,
                 now: Callable[[], datetime] = lambda: datetime.now(UTC),
                 monotonic: Callable[[],float]=clock.monotonic, enabled: bool=False):
        self._resolve, self._current, self._get = resolve_grant, still_current, transport
        self._now, self._clock, self._enabled = now, monotonic, enabled

    def read(self, authenticated_owner: str|None):
        """Returns (minimal structured summary, private board or None)."""
        if self._enabled is not True or not _text(authenticated_owner,256):
            return _connection("disconnected"), None
        try:
            g=self._resolve(authenticated_owner)
            if g is None: return _connection("disconnected"),None
            if (not isinstance(g,Grant) or g.owner!=authenticated_owner or
                not _int(g.cal_account_id) or not _text(g.revision,256) or
                type(g.scopes) is not frozenset or g.scopes!=SCOPES or type(g.show_booking_titles) is not bool):
                raise Reauthorize()
            if self._current(g) is not True: raise Reauthorize()
            zone=_zone(g.zone); now=self._now()
            if now.tzinfo is None: raise Unavailable()
            now=now.astimezone(UTC); day=now.astimezone(zone).date()
            lo=_local(day,"00:00",zone); hi=_local(day+timedelta(days=7),"00:00",zone)
            started=self._clock(); deadline=started+6.5
            def get(path,query=()):
                if path not in ENDPOINTS: raise ProviderError()
                if self._current(g) is not True: raise Reauthorize()
                remaining=deadline-self._clock()
                if remaining<=0: raise ProviderError()
                headers={"Accept":"application/json"}
                if ENDPOINTS[path]: headers["cal-api-version"]=ENDPOINTS[path]
                try:
                    status, raw=self._get(g,ORIGIN+path,tuple(query),headers,min(1.2,remaining))
                except Exception: raise ProviderError() from None
                if status in (401,403): raise Reauthorize()
                if (self._clock()>deadline or status!=200 or type(raw) is not bytes or
                    not 0<len(raw)<=MAX_BYTES): raise ProviderError()
                try: value=json.loads(raw,object_pairs_hook=_unique,parse_constant=_bad_const)
                except (ValueError, RecursionError): raise ProviderError() from None
                if not isinstance(value,dict) or value.get("status")!="success" or "data" not in value:
                    raise ProviderError()
                return value

            # Revalidate Cal account binding before reading any calendar data.
            profile=get("/v2/me")["data"]
            if not isinstance(profile,dict) or not _int(profile.get("id")) or profile["id"]!=g.cal_account_id:
                raise Reauthorize()
            coverage={k:"unavailable" for k in ("calendars","busy","bookings","schedule")}
            calendars=[]; selected=[]; busy=[]; bookings=[]; windows=[]
            try:
                data=get("/v2/calendars")["data"]
                if not isinstance(data,dict): raise ProviderError()
                groups,truncated=_items(data.get("connectedCalendars"),MAX_CALENDARS)
                seen=set()
                for group in groups:
                    if not isinstance(group,dict): truncated=True;continue
                    try: rows,too_many=_items(group.get("calendars"),MAX_CALENDARS)
                    except ProviderError: truncated=True;continue
                    truncated |= too_many
                    for r in rows:
                        if len(calendars)>=MAX_CALENDARS: truncated=True;break
                        if (not isinstance(r,dict) or not _int(r.get("credentialId")) or
                             not _text(r.get("externalId"),512) or type(r.get("isSelected")) is not bool):
                            truncated=True;continue
                        key=(r["credentialId"],r["externalId"])
                        if key in seen: truncated=True;continue
                        seen.add(key); n=len(calendars)+1
                        integration=r.get("integration")
                        provider={"google_calendar":"Google","office365_calendar":"Outlook",
                                  "apple_calendar":"Apple","ics_feed_calendar":"ICS"}.get(
                                    integration if isinstance(integration,str) else "", "Connected")
                        # Provider names/addresses are often email identifiers. Deliberately
                        # show neutral numbered labels; raw external IDs stay in this stack.
                        calendars.append({"key":f"c{n}","label":f"{provider} calendar {n}","selected":r["isSelected"]})
                        if r["isSelected"]: selected.append(f"{key[0]},{key[1]}")
                coverage["calendars"]="partial" if truncated else "complete"
            except ProviderError: pass

            if selected:
                try:
                    data=get("/v2/calendars/busy-times",(
                        ("timeZone",zone.key),("dateFrom",day.isoformat()),
                        ("dateTo",(day+timedelta(days=6)).isoformat()),
                        *(("calendar",s) for s in selected[:MAX_SELECTED])))["data"]
                    rows,truncated=_items(data,MAX_BUSY)
                    truncated |= len(selected)>MAX_SELECTED or coverage["calendars"]!="complete"
                    periods=[]
                    for r in rows:
                        try:
                            if not isinstance(r,dict): raise ProviderError()
                            p=_clip(_instant(r.get("start")),_instant(r.get("end")),lo,hi)
                            if p: periods.append(p)
                        except ProviderError: truncated=True
                    # Merge adjacent and overlapping busy blocks; no unreliable source
                    # label or calendar attribution. No assertion that gaps are free.
                    merged=[]
                    for a,b in sorted(periods):
                        if merged and a<=merged[-1][1]: merged[-1]=(merged[-1][0],max(b,merged[-1][1]))
                        else: merged.append((a,b))
                    busy=[{"key":f"b{i}","start":_iso(a),"end":_iso(b)} for i,(a,b) in enumerate(merged,1)]
                    coverage["busy"]="partial" if truncated else "complete"
                except ProviderError: pass
            elif coverage["calendars"]=="complete":
                coverage["busy"]="not_requested"

            # The provider filters on start-after and end-before, not overlap.
            # Use a finite one-day padding and mark bookings partial *always*.
            # Long overlapping bookings beyond padded bounds can be missing.
            try:
                base=(("limit",str(PAGE_SIZE)),("afterStart",_iso(lo-timedelta(days=1))),
                      ("beforeEnd",_iso(hi+timedelta(days=1))))
                seen_uid=set(); cursors=set(); cursor=None; rows_out=[]
                for _ in range(MAX_PAGES):
                    page=get("/v2/bookings",base+(("cursor",cursor),) if cursor else base)
                    rows,_over=_items(page["data"],PAGE_SIZE)
                    for r in rows:
                        try:
                            if not isinstance(r,dict): raise ProviderError()
                            uid=r.get("uid"); status=r.get("status")
                            if not _text(uid,256) or uid in seen_uid: continue
                            seen_uid.add(uid)
                            if status not in ("accepted","pending"): continue
                            hosts=r.get("hosts")
                            if not isinstance(hosts,list) or len(hosts)>32 or not any(
                                 isinstance(h,dict) and _int(h.get("id")) and h["id"]==g.cal_account_id for h in hosts):
                                continue
                            a,b=_instant(r.get("start")),_instant(r.get("end"))
                            if _clip(a,b,lo,hi) is None: continue
                            title=r.get("title")
                            # A title can itself contain sensitive contact details;
                            # suppress obvious email/URL/phone strings.
                            if not g.show_booking_titles or not _text(title,160) or re.search(r"@|https?://|\+\d[\d ()-]{7,}",title,re.I):
                                title="Cal.com booking"
                            rows_out.append((a,b,title,status))
                        except ProviderError: continue
                    pg=page.get("pagination")
                    if not isinstance(pg,dict) or type(pg.get("hasMore")) is not bool: break
                    if pg["hasMore"] is False: break
                    cursor=pg.get("nextCursor")
                    if not _text(cursor,2048) or cursor in cursors: break
                    cursors.add(cursor)
                    if len(rows_out)>=MAX_BOOKINGS: break
                bookings=[{"key":f"k{i}","title":title,"start":_iso(a),"end":_iso(b),"status":status}
                          for i,(a,b,title,status) in enumerate(sorted(rows_out)[:MAX_BOOKINGS],1)]
                coverage["bookings"]="partial"
            except ProviderError:
                # An initial or later failed page is not represented as an empty
                # verified list; keep lane unavailable (no stale partial results).
                pass

            try:
                data=get("/v2/schedules/default")["data"]
                if (not isinstance(data,dict) or not _int(data.get("ownerId")) or
                    data["ownerId"]!=g.cal_account_id or data.get("isDefault") is not True):
                    raise ProviderError()
                local_zone=_zone(data.get("timeZone"))
                rules,rules_extra=_items(data.get("availability"),24)
                overrides,override_extra=_items(data.get("overrides"),24)
                truncated=rules_extra or override_extra
                # Unknown/truncated rules or overrides could turn a purported
                # working window into an exception; don't guess.
                if truncated: raise ProviderError()
                by_day={}; by_weekday={}
                weekdays={"Monday":0,"Tuesday":1,"Wednesday":2,"Thursday":3,"Friday":4,"Saturday":5,"Sunday":6}
                for row in rules:
                    if not isinstance(row,dict) or not isinstance(row.get("days"),list) or len(row["days"])>7:
                        raise ProviderError()
                    for d in row["days"]:
                        if d not in weekdays: raise ProviderError()
                        by_weekday.setdefault(weekdays[d],[]).append((row.get("startTime"),row.get("endTime")))
                for row in overrides:
                    if not isinstance(row,dict): raise ProviderError()
                    d=_civil(row.get("date")); by_day.setdefault(d,[]).append((row.get("startTime"),row.get("endTime")))
                first=lo.astimezone(local_zone).date()-timedelta(days=1)
                last=(hi-timedelta(microseconds=1)).astimezone(local_zone).date()
                spans=[]
                for offset in range((last-first).days+1):
                    d=first+timedelta(days=offset)
                    for start,end in by_day.get(d,by_weekday.get(d.weekday(),[])):
                        try:
                            a,b=_local(d,start,local_zone),_local(d,end,local_zone)
                            p=_clip(a,b,lo,hi)
                            if p: spans.append(p)
                        except ProviderError: truncated=True
                truncated |= len(spans)>MAX_WINDOWS
                windows=[{"key":f"s{i}","start":_iso(a),"end":_iso(b)}
                         for i,(a,b) in enumerate(sorted(set(spans))[:MAX_WINDOWS],1)]
                coverage["schedule"]="partial" if truncated else "complete"
            except (ProviderError,TypeError): pass

            if self._current(g) is not True: raise Reauthorize()
            if self._clock()>deadline: raise Unavailable()
            board=_wire(coverage,calendars,busy,bookings,windows,day,zone,now,
                        max(0,int((self._clock()-started)*1000)))
            return _connection("connected"),board
        except Reauthorize: return _connection("reauthorize"),None
        except Exception: return _connection("unavailable"),None

def register_calendar_tool(server, *, owner_context=lambda: None, calendar: CalendarBoard|None=None):
    """Optional app-only registration. Default denies data and makes no calls.
    The verified gateway must install the authenticated owner context itself.
    A shared internal bearer or client-supplied header is not that proof.
    """
    from mcp.types import CallToolResult, TextContent, ToolAnnotations
    @server.tool(name="waypoint.calendar_board", title="Read Cal.com calendar board",
                 description="Read the bounded, authorized Cal.com calendar; no changes.",
                 annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False,
                                             idempotentHint=True,openWorldHint=True),
                 meta={"ui":{"visibility":["app"]}},structured_output=True)
    def calendar_board() -> CallToolResult:
        try:
            summary,board=calendar.read(owner_context()) if calendar else (_connection("disconnected"),None)
        except Exception:
            summary,board=_connection("unavailable"),None
        return CallToolResult(content=[TextContent(type="text",text="Calendar connection: "+summary["connection"]+".")],
                              structuredContent=summary,
                              **({"_meta":{"calendarBoard":board}} if board else {}))
    return calendar_board
