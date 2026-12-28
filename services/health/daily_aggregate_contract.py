"""Optional, default-unregistered Health aggregate contract, no listener/database/API.

Trusted future native scorer and server issuer must independently prove scope,
owner-bound consent and coverage. Never construct these contexts from request
JSON, widget.stats.read, a cache row, or a caller-supplied producer identity.
This validator does not establish actual grant/producer authenticity.
"""
from dataclasses import dataclass
from datetime import date,datetime,timedelta,time as civil_time,timezone
from zoneinfo import ZoneInfo
import json,re

SOURCE="noop-computed"
PUBLISHER="native-health-aggregate-publisher"
MAX_GRANT_SECONDS=30*86400
MAX_DAYS=30
MAX_BODY=512
METRICS={
    "recovery_score":("noop-charge-five-direct-sessionweighted-v1","score_0_100_tenths",0,1000,"health.recovery.daily.upload","health.recovery.daily.read"),
    "strain_effort":("noop-effort-edwards-hrr-fullday-v1","score_0_100_tenths",0,1000,"health.strain.daily.upload","health.strain.daily.read"),
    "hrv_rmssd_ms":("noop-rmssd-sessionweighted-v1","ms_tenths",1,20_000,"health.hrv.daily.upload","health.hrv.daily.read"),
}
ID=re.compile(r"[A-Za-z0-9_.:-]{1,128}")
REVISION=re.compile(r"[a-f0-9]{64}")
REQUEST_ID=re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")

class InvalidAggregate(ValueError):pass

def need(ok):
    if not ok:raise InvalidAggregate("unavailable")
def ident(value):return type(value) is str and ID.fullmatch(value) is not None
def rev(value):return type(value) is str and REVISION.fullmatch(value) is not None
def civil(value):
    need(type(value) is str and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",value) is not None)
    try:d=date.fromisoformat(value)
    except ValueError:raise InvalidAggregate("unavailable") from None
    need(d.isoformat()==value);return d

def unique(items):
    out={}
    for k,v in items:
        need(k not in out);out[k]=v
    return out

def invalid_constant(_):raise InvalidAggregate("unavailable")

@dataclass(frozen=True)
class TrustedAggregateGrant:
    owner_ref:str
    consent_ref:str
    producer_ref:str
    reviewed_producer_revision:str
    metric:str
    method:str
    time_zone:str
    first_day:str
    consented_at:int
    expires_at:int
    explicitly_selected:bool=False
    enabled:bool=False

@dataclass(frozen=True)
class VerifiedAggregatePublisher:
    # INTERNAL future trusted server-side issuer composition only.
    owner_ref:str
    consent_ref:str
    producer_ref:str
    producer_revision:str
    session_ref:str
    scopes:frozenset[str]
    channel:str
    authenticated:bool=False
    request_bound:bool=False

@dataclass(frozen=True)
class ValidatedAggregate:
    day:str
    request_id:str
    expected_version:int
    metric:str
    value_tenths:int
    source:str
    method:str
    unit:str
    producer_revision:str

def validate_upload(raw:bytes,ctx:VerifiedAggregatePublisher,grant:TrustedAggregateGrant,*,now:int,approved_revisions:frozenset[str])->ValidatedAggregate:
    """Pure strict gate only, no receipt write, database, API or grant minting.

    Future versioned CAS/idempotency storage must partition (owner, consent,
    metric, day), bind the exact request digest, and purge on revocation/expiry.
    An invalid/missing metric is unavailable, never a substitute zero.
    """
    need(type(ctx) is VerifiedAggregatePublisher and type(grant) is TrustedAggregateGrant)
    need(type(grant.metric) is str and grant.metric in METRICS)
    method,unit,lo,hi,upload_scope,_read_scope=METRICS[grant.metric]
    need(grant.explicitly_selected is True and grant.enabled is True and grant.method==method)
    need(ctx.authenticated is True and ctx.request_bound is True and ctx.channel==PUBLISHER
         and type(ctx.scopes) is frozenset and ctx.scopes==frozenset((upload_scope,)))
    need(all(ident(x) for x in (ctx.owner_ref,ctx.consent_ref,ctx.producer_ref,ctx.session_ref,grant.owner_ref,grant.consent_ref,grant.producer_ref)))
    need((ctx.owner_ref,ctx.consent_ref,ctx.producer_ref)==(grant.owner_ref,grant.consent_ref,grant.producer_ref))
    need(type(approved_revisions) is frozenset and bool(approved_revisions) and all(rev(x) for x in approved_revisions)
         and rev(ctx.producer_revision) and ctx.producer_revision==grant.reviewed_producer_revision and ctx.producer_revision in approved_revisions)
    need(type(now) is int and type(grant.consented_at) is int and type(grant.expires_at) is int
         and 0<=grant.consented_at<=now<grant.expires_at<=grant.consented_at+MAX_GRANT_SECONDS and grant.expires_at<2**53)
    need(type(grant.time_zone) is str and 0<len(grant.time_zone)<=128)
    try:
        zone=ZoneInfo(grant.time_zone)
        today=datetime.fromtimestamp(now,zone).date()
        first_allowed=datetime.fromtimestamp(grant.consented_at,zone).date()+timedelta(days=1)
    except (ValueError,OverflowError,OSError,KeyError):raise InvalidAggregate("unavailable") from None
    need(civil(grant.first_day)==first_allowed)
    need(type(raw) is bytes and 0<len(raw)<=MAX_BODY)
    try:body=json.loads(raw,object_pairs_hook=unique,parse_constant=invalid_constant)
    except (UnicodeError,ValueError,TypeError,RecursionError):raise InvalidAggregate("unavailable") from None
    need(type(body) is dict and set(body)=={"schemaVersion","requestId","day","expectedVersion","metric","valueTenths"})
    need(type(body["schemaVersion"]) is int and body["schemaVersion"]==1
         and type(body["requestId"]) is str and REQUEST_ID.fullmatch(body["requestId"]) is not None
         and type(body["expectedVersion"]) is int and 0<=body["expectedVersion"]<9_007_199_254_740_990
         and type(body["metric"]) is str and body["metric"]==grant.metric
         and type(body["valueTenths"]) is int and lo<=body["valueTenths"]<=hi)
    d=civil(body["day"])
    need(max(first_allowed,today-timedelta(days=MAX_DAYS))<=d<today)
    # Native scorer still uses fixed 86400s calendar windows; refuse DST-edge
    # days until transition-aware source proof is implemented, never relabel.
    start=datetime.combine(d,civil_time.min,tzinfo=zone).astimezone(timezone.utc)
    end=datetime.combine(d+timedelta(days=1),civil_time.min,tzinfo=zone).astimezone(timezone.utc)
    need((end-start).total_seconds()==86400)
    return ValidatedAggregate(body["day"],body["requestId"],body["expectedVersion"],grant.metric,
                              body["valueTenths"],SOURCE,method,unit,ctx.producer_revision)
