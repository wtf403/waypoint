"""Disabled native EventKit current-record aggregate-only projection.
No route mounted, token issuance, provider call, actual persistence or widget
source change. Native current records NEVER establish scheduled/streak coverage.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime,timezone,date
import json,re
from zoneinfo import ZoneInfo

PATH="/api/native/habits/v1/current-observation"
PUBLISH_SCOPE="habits.native.current.publish"
READ_SCOPE="habits.native.current.read"
AUDIENCE="waypoint-native-habits-current"
WIDGET_SCOPE="widget.stats.read"
WIDGET_AUDIENCE="https://waypoint.403.wtf"
MAX_BYTES=1024
MAX_RECORDS=80
TTL=60
KIND="waypoint.native-habits-current"
OPAQUE=re.compile(r"[A-Za-z0-9_-]{32,128}")
def need(x):
    if not x:raise ValueError("native current observation unavailable")
def exact(x,ks):return type(x) is dict and set(x)==set(ks)
def opaque(x):return type(x) is str and OPAQUE.fullmatch(x) is not None
def count(x,limit):return type(x) is int and 0<=x<=limit
def stamp(d):return d.astimezone(timezone.utc).isoformat().replace("+00:00","Z")
def clock():return datetime.now(timezone.utc)
def parse(data):
    need(type(data) is bytes and 0<len(data)<=MAX_BYTES)
    def unique(pairs):
        d={}
        for k,v in pairs:need(k not in d);d[k]=v
        return d
    def bad(_):raise ValueError("invalid number")
    return json.loads(data.decode("utf-8"),object_pairs_hook=unique,parse_constant=bad)
def timestamp(v):
    need(type(v) is str and re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z",v))
    return datetime.fromisoformat(v[:-1]+"+00:00")
def empty(status="unavailable"):
    return {"schemaVersion":1,"kind":KIND,"status":status,
            "coverage":"unknown","occurrenceCoverage":"unknown"}
def widget_unavailable():
    # Existing schema1 widget must not receive ready counts or a zero streak.
    return dict(schemaVersion=1,kind="waypoint.widget-stats",availability="unavailable",
        observed_at=None,date=None,timezone=None,scheduled_total=None,done=None,streak_days=None,state="unknown",synthetic=False)

@dataclass(frozen=True)
class VerifiedNativeCurrentGrant:
    owner_ref:str; installation_ref:str; mapping_revision:str
    audience:str; scopes:frozenset; expires_at:int
    request_ref:str; sequence:int
    authenticated:bool=False; request_bound:bool=False

@dataclass(frozen=True)
class ConsentedNativeListBinding:
    # trusted server enrollment: owner explicitly enables sharing these
    # current-record COUNTS only. Native associates exact local selected list
    # with this opaque revision locally; no Apple/CloudKit identifier sent.
    owner_ref:str; installation_ref:str; mapping_revision:str; time_zone:str
    expires_at:int; explicitly_confirmed:bool=False; share_current_counts:bool=False
    source:str="native-eventkit-selected-current"

@dataclass(frozen=True)
class AcceptedCurrent:
    owner_ref:str; installation_ref:str; mapping_revision:str; sequence:int
    expires_at:float; status:str; observed_at:str|None; day:str|None
    time_zone:str|None; observed_records:int|None; observed_completed_records:int|None

def verify_grant(c,scope,now):
    return type(c) is VerifiedNativeCurrentGrant and c.authenticated is True and c.request_bound is True and         all(opaque(v) for v in (c.owner_ref,c.installation_ref,c.mapping_revision,c.request_ref)) and         c.audience==AUDIENCE and type(c.scopes) is frozenset and c.scopes==frozenset((scope,)) and         type(c.expires_at) is int and 0<c.expires_at-now.timestamp()<=120 and type(c.sequence) is int and 0<c.sequence<=2**53-1
def verify_binding(b,c,scope,now):
    if type(b) is not ConsentedNativeListBinding or b.explicitly_confirmed is not True or b.share_current_counts is not True or not verify_grant(c,scope,now):return False
    if b.source!="native-eventkit-selected-current" or (b.owner_ref,b.installation_ref,b.mapping_revision)!=(c.owner_ref,c.installation_ref,c.mapping_revision):return False
    if type(b.expires_at) is not int or b.expires_at<=now.timestamp():return False
    try:
        need(type(b.time_zone) is str and len(b.time_zone)<=80 and re.fullmatch(r"[A-Za-z][A-Za-z0-9_+-]*(?:/[A-Za-z0-9_+-]+)*",b.time_zone))
        need(b.time_zone not in {"localtime","Factory"} and not b.time_zone.startswith(("right/","posix/")))
        ZoneInfo(b.time_zone)
    except Exception:return False
    return True

def admitted(data,b,c,now):
    need(verify_binding(b,c,PUBLISH_SCOPE,now))
    x=parse(data)
    need(type(x) is dict and type(x.get("schemaVersion")) is int and x["schemaVersion"]==1 and x.get("kind")==KIND)
    if x.get("status")=="unavailable":
        need(exact(x,("schemaVersion","kind","status")))
        return AcceptedCurrent(c.owner_ref,c.installation_ref,c.mapping_revision,c.sequence,
            min(b.expires_at,c.expires_at,now.timestamp()+TTL),"unavailable",None,None,None,None,None)
    need(exact(x,("schemaVersion","kind","status","observedAt","day","timeZone","coverage","occurrenceCoverage","observedRecords","observedCompletedRecords")))
    need(x["status"]=="observed" and x["coverage"]=="unknown" and x["occurrenceCoverage"]=="unknown")
    need(x["timeZone"]==b.time_zone)
    zone=ZoneInfo(b.time_zone);when=timestamp(x["observedAt"])
    need(type(x["day"]) is str and date.fromisoformat(x["day"]).isoformat()==x["day"])
    need(when.astimezone(zone).date().isoformat()==x["day"]==now.astimezone(zone).date().isoformat())
    need(0<=(now-when).total_seconds()<TTL and count(x["observedRecords"],MAX_RECORDS)
         and count(x["observedCompletedRecords"],x["observedRecords"]))
    return AcceptedCurrent(c.owner_ref,c.installation_ref,c.mapping_revision,c.sequence,
        min(b.expires_at,c.expires_at,when.timestamp()+TTL),"observed",x["observedAt"],x["day"],x["timeZone"],x["observedRecords"],x["observedCompletedRecords"])

class NativeCurrentProjection:
    """Proposed trusted detached gateway dependency contract, disabled default.
    commit_once must atomically match active mapping/grant, consume one-use
    request_ref, enforce newer server-issued sequence, replace latest only
    (no history), and clear on unavailable/revoked mapping. No provider read.
    Actual route/issuer/store implementation and approval are separate.
    """
    def __init__(self,binding_provider=None,commit_once=None,*,now=clock):
        if (binding_provider is None)!=(commit_once is None):raise ValueError("incomplete native current projection")
        if binding_provider is not None and (not callable(binding_provider) or not callable(commit_once)):raise ValueError("invalid composition")
        self._binding=binding_provider;self._commit=commit_once;self._now=now
    async def publish(self,method,path,body,context=None):
        if self._binding is None or path!=PATH:return 404,empty("disconnected")
        if method!="POST":return 405,empty()
        try:
            now=self._now();need(verify_grant(context,PUBLISH_SCOPE,now))
            b=self._binding();need(verify_binding(b,context,PUBLISH_SCOPE,now))
        except Exception:return 401,empty("unauthorized")
        try:
            value=admitted(body,b,context,now)
            again=self._now();need(self._binding()==b and verify_binding(b,context,PUBLISH_SCOPE,again) and value.expires_at>again.timestamp())
            # Transaction supplied by reviewed production authority; never
            # accept raw owner/list/installation/sequence from request JSON.
        except Exception:return 400,empty()
        try:
            if await self._commit(b,context,value) is not True:return 409,empty()
            return 202,{"schemaVersion":1,"kind":KIND,"status":"accepted-current-only","coverage":"unknown","occurrenceCoverage":"unknown"}
        except Exception:
            # Ambiguous transaction result: do not have caller blindly replay.
            return 503,empty()

def current_summary(record,binding,read_grant,*,now=None):
    """Separate authorized consumer; current observed record counts only."""
    now=now or clock()
    try:
        need(verify_binding(binding,read_grant,READ_SCOPE,now) and type(record) is AcceptedCurrent and
             (record.owner_ref,record.installation_ref,record.mapping_revision)==(binding.owner_ref,binding.installation_ref,binding.mapping_revision)
             and record.status=="observed" and type(record.sequence) is int and record.sequence>0 and record.expires_at>now.timestamp()
             and record.time_zone==binding.time_zone)
        when=timestamp(record.observed_at);zone=ZoneInfo(binding.time_zone)
        need(record.expires_at<=min(binding.expires_at,when.timestamp()+TTL) and 0<=(now-when).total_seconds()<TTL and record.day==when.astimezone(zone).date().isoformat()==now.astimezone(zone).date().isoformat()
             and count(record.observed_records,MAX_RECORDS) and count(record.observed_completed_records,record.observed_records))
        return {**empty("observed"),"source":"client-reported-selected-native-current-records",
             "observedAt":record.observed_at,"day":record.day,"timeZone":record.time_zone,
             "observedRecords":record.observed_records,"observedCompletedRecords":record.observed_completed_records}
    except Exception:return empty()

@dataclass(frozen=True)
class TrustedWidgetSourceChoice:
    owner_ref:str
    source:str
    choice_revision:str
    explicitly_selected:bool=False

def selected_widget_stats(choice,*,verified_widget_grant,legacy_read=None):
    """Future explicit owner source dispatch, NOT mounted in existing gateway.
    If native selected, NEVER call old progress/source snapshot fallback and
    NEVER transform current observation counts into scheduled totals. No native
    CoverageEvidence producer exists. Current widget ABI unavailable.
    """
    try:
        need(type(choice) is TrustedWidgetSourceChoice and choice.explicitly_selected is True and opaque(choice.owner_ref) and opaque(choice.choice_revision)
             and type(verified_widget_grant) is dict and verified_widget_grant.get("subject")==choice.owner_ref
             and verified_widget_grant.get("audience")==WIDGET_AUDIENCE and verified_widget_grant.get("scopes")==[WIDGET_SCOPE]
             and timestamp(verified_widget_grant.get("expires_at"))>clock())
        if choice.source=="native-eventkit-selected-current":
            return widget_unavailable()
        if choice.source=="explicit-existing-waypoint-progress" and callable(legacy_read):
            # Existing trusted schema validator/gateway remains required; this
            # branch is not selected by caller JSON or silently auto-fallback.
            return legacy_read()
    except Exception:pass
    return widget_unavailable()
