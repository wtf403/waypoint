"""Optional trusted Mem0 provider-side recent-date projection, default off.

No MCP dependency, storage path, credential, collection discovery, login, grant
minting or live route. The provider must reuse its existing approved local
Qdrant instance; never open its data path from another process.
"""
from dataclasses import dataclass
from datetime import date,datetime,timedelta,timezone
import re,time,unicodedata
from typing import Callable

SCOPE="memory.preview_recent_selected"
WINDOWS=frozenset((7,30,90))
MAX_ROWS=5
MAX_CONSENT=300
MAX_PROOF=30
MAX_TEXT_BYTES=2048
MAX_EXCERPT=180
OPAQUE=re.compile(r"[-A-Za-z0-9_.:]{1,128}")
UUID=re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
TIMESTAMP=re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})")
DATE=re.compile(r"\d{4}-\d{2}-\d{2}")

class RecentUnavailable(ValueError):pass

def require(ok):
    if not ok:raise RecentUnavailable("recent preview unavailable")

def utc_now():return int(datetime.now(timezone.utc).timestamp())

def parse_time(value):
    require(type(value) is str and bool(TIMESTAMP.fullmatch(value)))
    try:return datetime.fromisoformat(value.replace("Z","+00:00")).astimezone(timezone.utc)
    except (ValueError,OverflowError):raise RecentUnavailable("invalid recorded date") from None

def time_string(dt):
    return dt.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00","Z")

def active_expiry(value, observed):
    if value is None:return True
    if type(value) is not str or not DATE.fullmatch(value):return False
    try:return date.fromisoformat(value)>=observed.date()
    except ValueError:return False

def _opaque(*values):
    return all(type(x) is str and OPAQUE.fullmatch(x) for x in values)


@dataclass(frozen=True)
class VerifiedNamespace:
    """First-party verified account-to-provider namespace, no client-supplied owner.

    This service's existing gateway scopes data to a single user_id; a request
    for a narrower agent/run/workspace needs independently verified support.
    """
    account_ref: str
    session_ref: str
    mem0_owner: str
    store_ref: str
    verified: bool


@dataclass(frozen=True)
class PendingRecentConsent:
    """A proposal only. No actual grant, token, selected memory or data read."""
    namespace: VerifiedNamespace
    window_days: int

    def summary(self):
        return {"namespace":"Your verified private Mem0 owner namespace",
                "scope":SCOPE,"windowDays":self.window_days,"maxRows":MAX_ROWS,
                "fields":["recorded creation date","short memory text"],
                "automaticBroadSearch":False,"requiresExplicitApproval":True}


def prepare_namespace_consent(namespace,window_days):
    # UI selects a lookback for its *verified* namespace. No manually named
    # memory IDs, arbitrary user_id, query, filters, data discovery or list.
    require(type(namespace) is VerifiedNamespace and namespace.verified is True
            and _opaque(namespace.account_ref,namespace.session_ref,namespace.mem0_owner,namespace.store_ref)
            and type(window_days) is int and window_days in WINDOWS)
    return PendingRecentConsent(namespace,window_days)


@dataclass(frozen=True)
class VerifiedRecentRequest:
    """Trusted exact app-only request proof; never from tool arguments."""
    account_ref: str
    session_ref: str
    consent_ref: str
    scope: str
    issued_at: int
    expires_at: int


@dataclass(frozen=True)
class RecentConsent:
    """Current explicit owner-approved namespace selection. Resolver only."""
    account_ref: str
    session_ref: str
    consent_ref: str
    mem0_owner: str
    store_ref: str
    scope: str
    window_days: int
    max_rows: int
    preview_approved: bool
    issued_at: int
    expires_at: int


def valid_request(request,now):
    return (type(request) is VerifiedRecentRequest and request.scope==SCOPE
            and _opaque(request.account_ref,request.session_ref,request.consent_ref)
            and type(request.issued_at) is int and type(request.expires_at) is int
            and request.issued_at<=now<request.expires_at
            and 0<request.expires_at-request.issued_at<=MAX_PROOF)


def valid_consent(grant,request,now):
    return (valid_request(request,now) and type(grant) is RecentConsent
            and grant.scope==SCOPE and grant.preview_approved is True
            and (grant.account_ref,grant.session_ref,grant.consent_ref)==(
                request.account_ref,request.session_ref,request.consent_ref)
            and _opaque(grant.mem0_owner,grant.store_ref)
            and type(grant.window_days) is int and grant.window_days in WINDOWS
            and type(grant.max_rows) is int and grant.max_rows==MAX_ROWS
            and type(grant.issued_at) is int and type(grant.expires_at) is int
            and grant.issued_at<=request.issued_at<request.expires_at<=grant.expires_at
            and grant.issued_at<=now<grant.expires_at
            and 0<grant.expires_at-grant.issued_at<=MAX_CONSENT)


@dataclass(frozen=True)
class RecentMetadata:
    id: str
    owner: str
    created_at: str
    expiration_date: str | None


def _eligibility(row,owner,lower,upper):
    require(type(row) is RecentMetadata and type(row.id) is str and UUID.fullmatch(row.id)
            and row.owner==owner and active_expiry(row.expiration_date,upper))
    created=parse_time(row.created_at)
    require(lower<=created<=upper)
    return created


def _validate_rows(rows,grant,observed):
    require(type(rows) is list and len(rows)<=MAX_ROWS)
    upper=datetime.fromtimestamp(observed,timezone.utc)
    lower=upper-timedelta(days=grant.window_days)
    dates=[_eligibility(row,grant.mem0_owner,lower,upper) for row in rows]
    require(len({r.id for r in rows})==len(rows) and dates==sorted(dates,reverse=True))
    return dates


class QdrantOrderedRecentMetadata:
    """Exact one ordered metadata query inside the trusted provider.

    The existing verified embedded Qdrant supports payload-order scroll; Mem0
    get_all is not an equivalent fallback. The collection and store binding are
    immutable operator-provided configuration, not selectable by a tool caller.
    """
    def __init__(self,scroll:Callable,*,collection_name:str,store_ref:str,monotonic=time.monotonic):
        require(callable(scroll) and _opaque(collection_name,store_ref))
        self._scroll=scroll;self._collection=collection_name;self._store_ref=store_ref;self._monotonic=monotonic

    def read(self,grant,observed):
        try:
            require(type(grant) is RecentConsent and grant.preview_approved is True
                    and grant.scope==SCOPE and grant.store_ref==self._store_ref
                    and grant.max_rows==MAX_ROWS and type(grant.window_days) is int and grant.window_days in WINDOWS
                    and _opaque(grant.mem0_owner) and type(observed) is int
                    and grant.issued_at<=observed<grant.expires_at)
            # Optional provider-only dependency. No app Qdrant client/key/path.
            from qdrant_client import models as m
            upper=datetime.fromtimestamp(observed,timezone.utc)
            lower=upper-timedelta(days=grant.window_days)
            utc_day=upper.replace(hour=0,minute=0,second=0,microsecond=0)
            selected=m.Filter(must=[
                  m.FieldCondition(key="user_id",match=m.MatchValue(value=grant.mem0_owner)),
                  m.FieldCondition(key="created_at",range=m.DatetimeRange(gte=lower,lte=upper))],
                should=[
                  m.IsEmptyCondition(is_empty=m.PayloadField(key="expiration_date")),
                  m.FieldCondition(key="expiration_date",range=m.DatetimeRange(gte=utc_day))])
            start=self._monotonic()
            records,offset=self._scroll(collection_name=self._collection,
                scroll_filter=selected,limit=MAX_ROWS,
                order_by=m.OrderBy(key="created_at",direction=m.Direction.DESC),
                with_payload=["user_id","created_at","expiration_date"],with_vectors=False,timeout=3)
            # Embedded local scroll may internally scan/sort matching metadata;
            # no returned full rows or vectors. Discard slow result, do not page.
            require(self._monotonic()-start<=3 and offset is None
                    and type(records) is list and len(records)<=MAX_ROWS)
            rows=[]
            for record in records:
                require(type(record) is m.Record and record.vector is None and type(record.payload) is dict)
                p=record.payload
                require({"user_id","created_at"}<=set(p)<={"user_id","created_at","expiration_date"})
                rows.append(RecentMetadata(record.id,p["user_id"],p["created_at"],p.get("expiration_date")))
            _validate_rows(rows,grant,observed)
            return rows
        except Exception:
            raise RecentUnavailable("ordered recent metadata unavailable") from None


def _excerpt(record,row,upper):
    require(type(record) is dict and record.get("id")==row.id and record.get("user_id")==row.owner
            and parse_time(record.get("created_at"))==parse_time(row.created_at)
            and record.get("expiration_date")==row.expiration_date
            and active_expiry(record.get("expiration_date"),upper))
    text=record.get("memory")
    require(type(text) is str and 1<=len(text.encode("utf-8",errors="strict"))<=MAX_TEXT_BYTES)
    require(not any(unicodedata.category(c).startswith("C") and c not in "\n\r\t" for c in text))
    text=" ".join(text.split());require(bool(text))
    if len(text)>MAX_EXCERPT:text=text[:MAX_EXCERPT-1]+"…"
    return {"id":row.id,"createdAt":time_string(parse_time(row.created_at)),"text":text}


class ProviderRecentPreview:
    """Trusted dedicated route; neither configured nor registered by this source.

    resolve_current enforces current actual namespace consent. read_metadata
    must be the reviewed exact sorted/bounded metadata path, not get_all/search.
    get_one lives in the same provider process, only selected newest IDs.
    """
    def __init__(self,resolve_current=None,read_metadata=None,get_one=None,
                 *,enabled=False,clock=utc_now,monotonic=time.monotonic):
        self._resolve=resolve_current;self._read_metadata=read_metadata;self._get_one=get_one
        self._enabled=enabled is True;self._clock=clock;self._monotonic=monotonic
        if self._enabled:require(all(callable(x) for x in (resolve_current,read_metadata,get_one)))

    def _current(self,request):
        require(self._enabled and valid_request(request,self._clock()))
        grant=self._resolve(request);require(valid_consent(grant,request,self._clock()))
        return grant

    def recent(self,request):
        # No input IDs, user_id, collection, filter, text query, page or cursor.
        # A first-party owner-consented namespace resolves this bounded policy.
        if not self._enabled:return {"status":"unavailable"}
        try:
            start=self._monotonic()
            grant=self._current(request);observed=self._clock()
            meta=self._read_metadata(grant,observed);_validate_rows(meta,grant,observed)
            require(self._current(request)==grant and self._monotonic()-start<=5)
            rows=[];upper=datetime.fromtimestamp(observed,timezone.utc)
            for row in meta:
                require(self._current(request)==grant and self._monotonic()-start<=5)
                record=self._get_one(row.id)
                rows.append(_excerpt(record,row,upper));del record
            require(self._current(request)==grant and self._monotonic()-start<=5
                    and all(active_expiry(r.expiration_date,datetime.fromtimestamp(self._clock(),timezone.utc)) for r in meta))
            return {"status":"ready","rows":rows,"windowDays":grant.window_days,
                    "observedAt":time_string(upper)}
        except Exception:
            return {"status":"unavailable"}
