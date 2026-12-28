"""Private source-only Notebook -> Learning metadata projection.

The producer receives the exact result of an already authorized, explicit
owner-selected Notebook read, and only a separate verified owner sharing grant.
The consumer serves a locally materialized projection to a separately verified
app-only MCP read. No provider transport, credentials, route, scope registration,
or request-supplied owner/authorization flags. No background or mount reads.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
import re
from threading import RLock
import time
from urllib.parse import urlsplit

TOOL = "notebook.learning.selected"
KIND = "waypoint.notebook.learning"
MCP_AUDIENCE = "https://waypoint.403.wtf/life-os/mcp"
MCP_SCOPE = "waypoint.mcp.read"
NOTEBOOK_SCOPE = "notebook.learning.read"  # proposed, not registered
GOOGLE_SCOPE = "https://www.googleapis.com/auth/notebook.readonly"
SHARE_MODE = "owner-selected-learning-read-v1"
MAX_NOTEBOOKS = 12
MAX_SOURCE_COUNT = 50
MAX_PROVIDER_TTL_MS = 300_000
MAX_CONTEXT_TTL_MS = 30_000
MAX_CACHE_ENTRIES = 16
MAX_REVISION = 2**53-1
HEX = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z", re.ASCII)
ISO = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}Z\Z", re.ASCII)


class ProjectionError(ValueError):
    """Fixed generic failure, never provider/sensitive metadata in errors."""


def need(ok):
    if not ok:
        raise ProjectionError("Notebook Learning projection unavailable")


def exact(obj, keys):
    return type(obj) is dict and set(obj) == set(keys)


def ref(value):
    return type(value) is str and HEX.fullmatch(value) is not None


def number(value, minimum=0, maximum=MAX_REVISION):
    return type(value) is int and minimum <= value <= maximum


def notebook_id(value):
    return type(value) is str and UUID.fullmatch(value) is not None


def wall_ms():
    return int(time.time() * 1000)


def iso_epoch(value):
    need(type(value) is str and ISO.fullmatch(value) is not None)
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
        need(parsed.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z") == value)
        delta=parsed-datetime(1970,1,1,tzinfo=timezone.utc)
        return delta.days*86400000+delta.seconds*1000+delta.microseconds//1000
    except (ValueError, OverflowError, OSError):
        raise ProjectionError("Notebook Learning projection unavailable") from None


def label(value):
    if value is None:
        return None
    need(type(value) is str and len(value) <= 500)
    # The provider adapter can return title:null; preserve unknown. Do not
    # invent a course title or adopt unsafe control/bidi text as a label.
    need(not any(ord(c)<32 or 127<=ord(c)<=159 or 0xD800<=ord(c)<=0xDFFF or
         c in "\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069" for c in value))
    need(len(value.encode("utf-16-le"))//2<=500)
    return value if value.strip() else None


def approved_link(value, nid):
    if value is None:
        return None
    need(type(value) is str and 1<=len(value)<=2048 and not any(c.isspace() or ord(c)<32 or ord(c)==127 for c in value)
         and "\\" not in value and "?" not in value and "#" not in value)
    try:
        url=urlsplit(value)
        need(url.scheme=="https" and url.netloc in ("notebook.google.com","notebooklm.google.com") and
             url.username is None and url.password is None and url.port is None and not url.query and not url.fragment and
             url.path.lower()=="/notebook/"+nid and value=="https://"+url.netloc+url.path)
    except (ValueError,UnicodeError):
        raise ProjectionError("Notebook Learning projection unavailable") from None
    return value  # exact previously owner-confirmed link metadata; never fetch.


@dataclass(frozen=True)
class SelectedNotebookRef:
    notebook_id: str
    approved_open_url: str|None


@dataclass(frozen=True)
class CurrentNotebookShare:
    # Pseudonymous refs derived by separately reviewed server verification. No
    # user-supplied identity, public client ID, raw grant token or email allowed.
    owner_ref: str
    client_ref: str
    provider_grant_ref: str
    selection_revision: int
    provider_expires_at_ms: int
    selected: tuple[SelectedNotebookRef,...]
    share_ref: str
    share_revision: int
    share_expires_at_ms: int
    share_mode: str = SHARE_MODE
    provider_scope: str = GOOGLE_SCOPE
    verified: bool = False
    approved: bool = False


@dataclass(frozen=True)
class VerifiedOwnerSelectedRead:
    # Server-only proof that the owner explicitly requested the selected read
    # and separately approved its metadata projection for the exact app client.
    owner_ref: str
    browser_session_ref: str
    current: CurrentNotebookShare
    issued_at_ms: int
    expires_at_ms: int
    authenticated: bool = False
    request_bound: bool = False
    explicit_selected_read: bool = False
    explicit_learning_share: bool = False
    provenance: str = "owner-browser-selected-read-v1"


@dataclass(frozen=True)
class VerifiedNotebookMcpRead:
    # Construct only after existing issuer verification and a separately
    # authorized, request-bound Notebook read grant for the approved app client.
    # `app_only` is trusted tool-dispatch policy, not an HTTP argument/claim.
    owner_ref: str
    client_ref: str
    session_ref: str
    issued_at_ms: int
    expires_at_ms: int
    grant_expires_at_ms: int
    scopes: frozenset[str]
    audience: str
    tool_name: str
    authenticated: bool = False
    request_bound: bool = False
    app_only: bool = False
    transport: str = "mcp-bearer"


def _time_bound(issued, expiry, now):
    return (number(now,1) and number(issued,1) and number(expiry,1) and
            issued<=now<expiry and expiry-issued<=MAX_CONTEXT_TTL_MS)


def _share(value, owner, client, now):
    need(type(value) is CurrentNotebookShare and value.verified is True and value.approved is True and
         value.owner_ref==owner and value.client_ref==client and ref(owner) and ref(client) and
         ref(value.provider_grant_ref) and ref(value.share_ref) and number(value.selection_revision) and
         number(value.share_revision) and number(value.provider_expires_at_ms,now+1) and
         number(value.share_expires_at_ms,now+1) and value.share_mode==SHARE_MODE and value.provider_scope==GOOGLE_SCOPE and
         type(value.selected) is tuple and len(value.selected)<=MAX_NOTEBOOKS)
    ids=set()
    for entry in value.selected:
        need(type(entry) is SelectedNotebookRef and notebook_id(entry.notebook_id) and entry.notebook_id not in ids)
        ids.add(entry.notebook_id)
        approved_link(entry.approved_open_url,entry.notebook_id)
    return value


def _owner_context(ctx, now):
    need(type(ctx) is VerifiedOwnerSelectedRead and ctx.authenticated is True and ctx.request_bound is True and
         ctx.explicit_selected_read is True and ctx.explicit_learning_share is True and
         ctx.provenance=="owner-browser-selected-read-v1" and ref(ctx.owner_ref) and ref(ctx.browser_session_ref) and
         _time_bound(ctx.issued_at_ms,ctx.expires_at_ms,now) and type(ctx.current) is CurrentNotebookShare)
    return _share(ctx.current,ctx.owner_ref,ctx.current.client_ref,now)


def _mcp_context(ctx, now):
    need(type(ctx) is VerifiedNotebookMcpRead and ctx.authenticated is True and ctx.request_bound is True and
         ctx.app_only is True and ctx.transport=="mcp-bearer" and ctx.tool_name==TOOL and ctx.audience==MCP_AUDIENCE and
         ref(ctx.owner_ref) and ref(ctx.client_ref) and ref(ctx.session_ref) and
         type(ctx.scopes) is frozenset and ctx.scopes==frozenset((MCP_SCOPE,NOTEBOOK_SCOPE)) and
         _time_bound(ctx.issued_at_ms,ctx.expires_at_ms,now) and
         number(ctx.grant_expires_at_ms,ctx.expires_at_ms,now+3_600_000))
    return ctx


def _selection_digest(share):
    # Private equality fence. Never exported; even accidental missing revision
    # increment won't let stale/outside rows leak after changed selection.
    data=[(item.notebook_id,item.approved_open_url) for item in share.selected]
    return sha256(json.dumps(data,ensure_ascii=True,separators=(",",":")).encode("ascii")).hexdigest()


def _binding(share):
    return (share.owner_ref,share.client_ref,share.provider_grant_ref,share.selection_revision,
            share.share_ref,share.share_revision,_selection_digest(share))


def _row_id(share,nid):
    # Stable presentation key within owner/provider grant; never a token,
    # lookup argument or grant. Raw provider notebook IDs are not exported.
    return sha256(("waypoint-notebook-learning-row-v1\0"+share.owner_ref+"\0"+share.provider_grant_ref+"\0"+nid).encode("ascii")).hexdigest()


@dataclass(frozen=True)
class CourseRow:
    id: str
    title: str|None
    created_at: str|None
    source_count: int
    source_count_truncated: bool
    open_url: str|None

    def wire(self):
        # kind/provider/thumbnail are local presentation tags, not Google
        # course/thumbnail APIs, scores or invented content. No source rows.
        return {"id":self.id,"kind":"notebook","provider":"gemini-notebook","title":self.title,
                "createdAt":self.created_at,"sourceCount":self.source_count,"sourceCountTruncated":self.source_count_truncated,
                "openUrl":self.open_url,"thumbnailKind":"notebook-placeholder"}


@dataclass(frozen=True)
class MaterializedNotebookProjection:
    binding: tuple
    observed_at: str
    observed_ms: int
    expires_at_ms: int
    courses: tuple[CourseRow,...]


def project_selected(snapshot, share:CurrentNotebookShare, now):
    """Pure exact adapter-result reduction; no external IO or extra lookup.

    Call only inside validated publish path with current verified share. The
    raw provider selected result (which has source metadata) is not retained.
    """
    need(type(share) is CurrentNotebookShare)
    _share(share,share.owner_ref,share.client_ref,now)
    need(exact(snapshot,("schemaVersion","status","observedAt","expiresInMs","notebooks")) and
         type(snapshot["schemaVersion"]) is int and snapshot["schemaVersion"]==1 and snapshot["status"]=="ready" and
         number(snapshot["expiresInMs"],1,MAX_PROVIDER_TTL_MS) and type(snapshot["notebooks"]) is list and
         len(snapshot["notebooks"])==len(share.selected))
    observed=iso_epoch(snapshot["observedAt"])
    expiry=min(observed+snapshot["expiresInMs"],share.provider_expires_at_ms,share.share_expires_at_ms)
    need(observed<=now<expiry)
    courses=[]
    for raw,entry in zip(snapshot["notebooks"],share.selected):
        # Adapter readSelected yields all explicitly selected IDs in selection
        # order. Refuse candidate-list results, omitted/extra/reordered entries,
        # wrong link or source counts. Never examine user source titles/URLs.
        need(exact(raw,("id","title","createdAt","openUrl","sourceCount","sourceCountTruncated","sources")) and
             raw["id"]==entry.notebook_id and notebook_id(raw["id"]) and raw["openUrl"]==entry.approved_open_url and
             number(raw["sourceCount"],0,MAX_SOURCE_COUNT) and type(raw["sourceCountTruncated"]) is bool and
             type(raw["sources"]) is list and len(raw["sources"])==raw["sourceCount"])
        for source in raw["sources"]:
            need(exact(source,("id","title","mimeType","state","createdAt","originalUrl")))
        created=raw["createdAt"]
        if created is not None:iso_epoch(created)
        courses.append(CourseRow(_row_id(share,entry.notebook_id),label(raw["title"]),created,raw["sourceCount"],
                                 raw["sourceCountTruncated"],approved_link(raw["openUrl"],entry.notebook_id)))
    return MaterializedNotebookProjection(_binding(share),snapshot["observedAt"],observed,expiry,tuple(courses))



def verify_materialized(value,share:CurrentNotebookShare,now):
    """Validate the minimized private Node producer envelope at local receiver.

    Requires an authenticated/envelope-integrity-verified private transport and
    an independently rechecked owner/share/selection binding. This parser is
    not cryptographic transport authentication, not a public request schema.
    """
    need(type(share) is CurrentNotebookShare)
    _share(share,share.owner_ref,share.client_ref,now)
    need(exact(value,("schemaVersion","kind","ownerRef","clientRef","providerGrantRef","selectionRevision",
                      "shareRef","shareRevision","selectionDigest","observedAt","expiresAtMs","courses")) and
         type(value["schemaVersion"]) is int and value["schemaVersion"]==1 and
         value["kind"]=="waypoint.notebook.learning.materialized" and
         value["ownerRef"]==share.owner_ref and value["clientRef"]==share.client_ref and
         value["providerGrantRef"]==share.provider_grant_ref and type(value["selectionRevision"]) is int and
         value["selectionRevision"]==share.selection_revision and value["shareRef"]==share.share_ref and
         type(value["shareRevision"]) is int and value["shareRevision"]==share.share_revision and
         value["selectionDigest"]==_selection_digest(share) and
         type(value["courses"]) is list and len(value["courses"])==len(share.selected))
    observed=iso_epoch(value["observedAt"]);expiry=value["expiresAtMs"]
    need(number(expiry,now+1,min(observed+MAX_PROVIDER_TTL_MS,share.provider_expires_at_ms,share.share_expires_at_ms)) and observed<=now)
    courses=[]
    for raw,entry in zip(value["courses"],share.selected):
        need(exact(raw,("id","kind","provider","title","createdAt","sourceCount","sourceCountTruncated","openUrl","thumbnailKind")) and
             raw["id"]==_row_id(share,entry.notebook_id) and raw["kind"]=="notebook" and raw["provider"]=="gemini-notebook" and
             raw["thumbnailKind"]=="notebook-placeholder" and raw["openUrl"]==entry.approved_open_url and
             number(raw["sourceCount"],0,MAX_SOURCE_COUNT) and type(raw["sourceCountTruncated"]) is bool)
        created=raw["createdAt"]
        if created is not None:iso_epoch(created)
        courses.append(CourseRow(raw["id"],label(raw["title"]),created,raw["sourceCount"],raw["sourceCountTruncated"],
                                 approved_link(raw["openUrl"],entry.notebook_id)))
    return MaterializedNotebookProjection(_binding(share),value["observedAt"],observed,expiry,tuple(courses))


def status(value):
    return {"schemaVersion":1,"kind":KIND,"status":value}


class NotebookLearningProjection:
    """Default-off local materialized cache; no automatic refresh or provider calls.

    `load_current_share` reads only local trusted owner-selection/share metadata,
    not provider contents; `verified_request` uses existing verified request
    context. Both are injected by a separately reviewed local composition, not
    public tool arguments. Do not instantiate with a provider read method. The
    ephemeral cache (max 16 owner/client pairs) avoids persisting private course
    labels, raw provider payload, or tokens. Owner re-reads selected metadata
    explicitly after expiration/restart. No hidden remote/backfill/list call.
    """
    def __init__(self, *, enabled=False, load_current_share=None, verified_request=None, clock=wall_ms):
        self._enabled=(enabled is True and callable(load_current_share) and callable(verified_request) and callable(clock))
        self._load_share=load_current_share if self._enabled else None
        self._request=verified_request if self._enabled else None
        self._clock=clock
        self._cache={}
        self._lock=RLock()

    def _now(self):
        n=self._clock()
        need(number(n,1))
        return n

    def _current(self,owner,client,now):
        value=self._load_share(owner,client)
        return None if value is None else _share(value,owner,client,now)

    def _drop_binding(self,key,binding):
        with self._lock:
            prior=self._cache.get(key)
            if prior is not None and prior.binding==binding:
                del self._cache[key]

    def publish_selected(self,ctx,snapshot):
        """Same-process/fictional direct adapter-result regression seam.

        Do not forward the raw provider snapshot to the MCP runtime. Production
        cross-process composition should use the Node producer and minimized
        `publish_materialized` after authenticated private transport verification.
        """
        return self._publish(ctx,snapshot,False)

    def publish_materialized(self,ctx,envelope):
        """Trusted local receiver of the already reduced private Node envelope.

        Both ctx and envelope must arrive through separately reviewed trusted
        local composition/integrity boundary, not any public MCP/HTTP argument.
        Rechecks all current owner/selection/share/expiry fields independently.
        """
        return self._publish(ctx,envelope,True)

    def _publish(self,ctx,snapshot,minimized):
        if not self._enabled:return status("disconnected")
        key=binding=None
        try:
            now=self._now();claimed=_owner_context(ctx,now)
            actual=self._current(claimed.owner_ref,claimed.client_ref,now)
            need(actual is not None and actual==claimed)
            key=(actual.owner_ref,actual.client_ref);binding=_binding(actual)
            if exact(snapshot,("schemaVersion","status")) and type(snapshot["schemaVersion"]) is int and snapshot["schemaVersion"]==1 and snapshot["status"] in ("disconnected","unavailable"):
                self._drop_binding(key,binding)
                return status("unavailable")
            projected=verify_materialized(snapshot,actual,now) if minimized else project_selected(snapshot,actual,now)
            later=self._now()
            need(_owner_context(ctx,later)==actual and self._current(*key,later)==actual and later<projected.expires_at_ms)
            with self._lock:
                for expired in tuple(k for k,v in self._cache.items() if v.expires_at_ms<=later):del self._cache[expired]
                previous=self._cache.get(key)
                # Never replace newer data with a delayed older projection for
                # the same binding, nor accept contradictory same-time payload.
                if previous is not None and previous.binding==binding:
                    if previous.observed_ms>projected.observed_ms or (previous.observed_ms==projected.observed_ms and previous!=projected):
                        return status("unavailable")
                need(key in self._cache or len(self._cache)<MAX_CACHE_ENTRIES)
                self._cache[key]=projected
            return {**status("published"),"courseCount":len(projected.courses)}
        except Exception:
            # Only a previously verified exact binding may invalidate its own
            # cache. Do not let a caller-shaped owner ref erase another record.
            if key is not None and binding is not None:self._drop_binding(key,binding)
            return status("unavailable")

    def read_selected(self, arguments=None):
        """Empty-argument application-only MCP read, no provider call or write."""
        if not self._enabled:return status("disconnected")
        try:
            need(arguments is None or exact(arguments,()))
            now=self._now();ctx=_mcp_context(self._request(),now);key=(ctx.owner_ref,ctx.client_ref)
            try:share=self._current(*key,now)
            except Exception:
                # A verified app request for this exact owner/client found a
                # revoked, expired or invalid current share. Drop its cache.
                with self._lock:self._cache.pop(key,None)
                return status("unavailable")
            if share is None:
                # Authenticated owner/app only; absent share is disconnected.
                with self._lock:self._cache.pop(key,None)
                return status("disconnected")
            binding=_binding(share)
            with self._lock:cached=self._cache.get(key)
            if cached is None:return status("unavailable")
            if cached.binding!=binding or cached.expires_at_ms<=now:
                self._drop_binding(key,cached.binding)
                return status("unavailable")
            # Freshly reverify request/owner/session and current share selection
            # after obtaining the materialized row. No stale output on change.
            later=self._now();again=_mcp_context(self._request(),later)
            need(again==ctx)
            try:current=self._current(*key,later)
            except Exception:
                self._drop_binding(key,binding);return status("unavailable")
            if current is None or current!=share:
                self._drop_binding(key,binding);return status("unavailable")
            ttl=min(cached.expires_at_ms,share.provider_expires_at_ms,share.share_expires_at_ms,ctx.grant_expires_at_ms)-later
            need(0<ttl<=MAX_PROVIDER_TTL_MS)
            with self._lock:need(self._cache.get(key)==cached)
            return {**status("ready"),"observedAt":cached.observed_at,"expiresInMs":ttl,
                    "courses":[row.wire() for row in cached.courses]}
        except Exception:
            return status("unavailable")


    def read_app_result(self, arguments=None):
        """Future app-only dispatcher envelope; never register by import.

        Use the already verified bounded selected projection; preserve the
        exact current owner/share checks and separate zero-argument tool.
        Keep metadata out of model-visible text and structuredContent.
        """
        wire=self.read_selected(arguments)
        count=len(wire["courses"]) if wire["status"]=="ready" else 0
        return {"content":[],"structuredContent":{"status":wire["status"],"count":count},
                "_meta":{"notebookLearningV1":wire}}
