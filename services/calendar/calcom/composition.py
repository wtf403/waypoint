"""Default-off, owner-selected Cal.com read board composition.
No HTTP client, credentials, OAuth grant, route, storage, deployment or data
access. Trust context and independently approved grant are injected by the
future verified owner-bound app gateway, never accepted from tool arguments.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime,timezone
from typing import Callable
from zoneinfo import ZoneInfo
import json,re,time
from calcom_calendar import (CalendarBoard,Grant,SCOPES,ENDPOINTS,ORIGIN,MAX_BYTES,
    MAX_CALENDARS,MAX_SELECTED,register_calendar_tool)

CONSENT='calcom-waypoint-selected-calendar-preview-v1'
APP_SCOPE='waypoint.calcom.read'  # source proposal only; not actually registered
DISCONNECTED={'schemaVersion':1,'view':'calendar','connection':'disconnected'}

def text(x,limit=256):
    return type(x)is str and 0<len(x)<=limit and not re.search(r'[\x00-\x1f\x7f]',x)
def integer(x):return type(x)is int and x>0
def need(condition):
    if not condition:raise ValueError('Calendar view unavailable')
def unique(items):
    result={}
    for k,v in items:
        need(k not in result)
        result[k]=v
    return result
def strict_load(raw):
    need(type(raw)is bytes and 0<len(raw)<=MAX_BYTES)
    return json.loads(raw,object_pairs_hook=unique,parse_constant=lambda v:need(False))

@dataclass(frozen=True)
class SelectedGrant:
    consent:str
    provider:Grant
    calendar_selection:tuple[tuple[int,str],...]
    # The official API reads compound profile, connected-calendar metadata,
    # booking records and schedule configuration even when output is minimal.
    # Approval for the board must expressly cover all four bounded reads.
    compound_read_approved:bool

@dataclass(frozen=True)
class VerifiedRequest:
    owner:str
    revision:str
    scopes:frozenset[str]
    verified_owner:bool
    app_only:bool
    request_bound:bool

@dataclass(frozen=True)
class Policy:
    # Only registered in a separately reviewed enabled deployment.
    enabled:bool
    verified_request:Callable[[],VerifiedRequest|None]
    approved_grant:Callable[[str],SelectedGrant|None]
    grant_current:Callable[[SelectedGrant],bool]
    # Owner-specific bounded GET-only vault transport; no tokens or client
    # credentials in args, result, iframe or model text. Must refuse redirect,
    # enforce TLS, deadline and response byte limit, verify current grant.
    get:Callable
    now:Callable=lambda:datetime.now(timezone.utc)
    monotonic:Callable=time.monotonic

def verified_request(policy):
    try:
        ctx=policy.verified_request()
        if type(ctx)is not VerifiedRequest or not (text(ctx.owner) and text(ctx.revision)
            and ctx.verified_owner is True and ctx.app_only is True and ctx.request_bound is True
            and type(ctx.scopes)is frozenset and ctx.scopes==frozenset((APP_SCOPE,))):
            return None
        # A broader unrelated app grant is not this board's authorization.
        return ctx
    except Exception:return None

def approved_selection(value,ctx):
    try:
        if type(value)is not SelectedGrant or value.consent!=CONSENT or value.compound_read_approved is not True:
            return False
        g=value.provider
        if type(g)is not Grant or g.owner!=ctx.owner or g.revision!=ctx.revision or type(g.scopes)is not frozenset or g.scopes!=SCOPES:
            return False
        if not integer(g.cal_account_id) or not text(g.zone,80) or type(g.show_booking_titles)is not bool:
            return False
        ZoneInfo(g.zone)
        s=value.calendar_selection
        # Exact user-selected provider pair. Reject delimiter ambiguity in the
        # documented credentialId,externalId query form rather than guessing.
        return (type(s)is tuple and 0<len(s)<=MAX_SELECTED and all(type(x)is tuple and len(x)==2 and
            integer(x[0]) and text(x[1],512) and ',' not in x[1] for x in s) and len(set(s))==len(s))
    except Exception:return False

def selected_inventory(raw,selection):
    # Upstream endpoint is a compound connected inventory read. Transport sees
    # that transient response only after independent consent; project exact
    # selected rows here, never expose raw labels/IDs to board output.
    obj=strict_load(raw);need(type(obj)is dict and obj.get('status')=='success' and type(obj.get('data'))is dict)
    groups=obj['data'].get('connectedCalendars')
    need(type(groups)is list and len(groups)<=MAX_CALENDARS)
    seen=set();chosen={};total=0
    for group in groups:
        need(type(group)is dict and type(group.get('calendars'))is list and len(group['calendars'])<=MAX_CALENDARS)
        for row in group['calendars']:
            total+=1;need(total<=MAX_CALENDARS and type(row)is dict and integer(row.get('credentialId'))
                and text(row.get('externalId'),512) and type(row.get('isSelected'))is bool)
            pair=(row['credentialId'],row['externalId']);need(pair not in seen);seen.add(pair)
            if pair in selection:
                # Explicit Waypoint selection does not modify Cal settings.
                # Require selected provider state too; don't read disallowed
                # calendar or silently substitute another selection.
                need(row['isSelected'] is True)
                chosen[pair]={'credentialId':pair[0],'externalId':pair[1],
                    'integration':row.get('integration') if text(row.get('integration'),64) else 'unknown',
                    'isSelected':True}
    need(set(chosen)==set(selection))
    return json.dumps({'status':'success','data':{'connectedCalendars':[{'calendars':[chosen[p] for p in selection]}]}},
                      separators=(',',':')).encode()

class BoundCalendarBoard:
    """Registered only when separately enabled; every call is context-bound.
    Board data is app-only metadata (host can still process metadata).
    Nothing here establishes trust for injected callbacks.
    """
    def __init__(self,policy:Policy):self.p=policy
    def owner(self):
        ctx=verified_request(self.p) if self.p.enabled is True else None
        return ctx.owner if ctx else None
    def read(self,owner):
        p=self.p
        if p.enabled is not True:return DISCONNECTED,None
        ctx=verified_request(p)
        if ctx is None or ctx.owner!=owner:return DISCONNECTED,None
        try:
            selected=p.approved_grant(owner)
            if selected is None:return DISCONNECTED,None
            if not approved_selection(selected,ctx):return {**DISCONNECTED,'connection':'reauthorize'},None
            grant=selected.provider
            def current(g):
                return (g==grant and verified_request(p)==ctx
                    and p.approved_grant(owner)==selected and p.grant_current(selected) is True)
            def transport(g,url,query,headers,deadline):
                need(current(g) and type(url)is str and url.startswith(ORIGIN))
                path=url[len(ORIGIN):]
                need(path in ENDPOINTS and type(query)is tuple and type(headers)is dict and 0<deadline<=1.2)
                expected={'Accept':'application/json'}
                if ENDPOINTS[path]:expected['cal-api-version']=ENDPOINTS[path]
                need(headers==expected)
                if path=='/v2/calendars/busy-times':
                    need(set(k for k,v in query)=={'timeZone','dateFrom','dateTo','calendar'})
                    wanted=[f'{i},{x}' for i,x in selected.calendar_selection]
                    need([v for k,v in query if k=='calendar']==wanted)
                elif path=='/v2/bookings':
                    need(set(k for k,v in query) in ({'limit','afterStart','beforeEnd'},{'limit','afterStart','beforeEnd','cursor'}))
                else:need(not query)
                status,raw=p.get(g,url,query,headers,deadline)
                # Grant revoked, changed or switched mid-read => no result.
                if not current(g):return 403,b''
                if status==200 and path=='/v2/calendars':
                    try:raw=selected_inventory(raw,selected.calendar_selection)
                    except Exception:return 403,b''
                return status,raw
            board=CalendarBoard(resolve_grant=lambda candidate:grant if candidate==owner else None,
                 still_current=current,transport=transport,now=p.now,monotonic=p.monotonic,enabled=True)
            result,private=board.read(owner)
            if not current(grant):return {**DISCONNECTED,'connection':'reauthorize'},None
            return result,private
        except Exception:return {**DISCONNECTED,'connection':'unavailable'},None

def mount(server,policy:Policy|None=None):
    """No tool added in default shipping catalog. Misspecified policy remains
    inert. Optional fixture route only when root explicitly enables it.
    Actual gateway must separately enforce app-only exact signed owner context."""
    if type(policy)is not Policy or policy.enabled is not True:return False
    if not all(callable(fn) for fn in (policy.verified_request,policy.approved_grant,policy.grant_current,policy.get)):
        return False
    private=BoundCalendarBoard(policy)
    register_calendar_tool(server,owner_context=private.owner,calendar=private)
    return True
