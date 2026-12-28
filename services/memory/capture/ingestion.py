"""Explicit single-item drop-to-Mem0 direct write, source-only and default off.

No filesystem reader, HTTP fetcher, LLM, model prompt, upload endpoint, credentials,
grant minting or live provider composition is present. Untrusted dropped bytes are
data, not instructions. A trusted first-party UI must approve exact draft bytes.
"""
from dataclasses import dataclass
from hashlib import sha256
from urllib.parse import urlsplit,urlunsplit
import ipaddress,json,re,sqlite3,unicodedata
from typing import Callable
# Provider-side capture must not import Waypoint MCP UI/runtime dependencies.
from ..recent.provider_recent import OPAQUE,UUID,utc_now

SCOPE="memory.ingest_explicit"
PROCESSING="direct-text-embedding-v1"
MAX_BYTES=2048
MAX_LINK=512
MAX_PROOF_SECONDS=30
MAX_CONSENT_SECONDS=300
LABEL=re.compile(r"[A-Za-z0-9][A-Za-z0-9_. -]{0,75}\.(?:txt|md)",re.I)
DOMAIN=re.compile(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?")
DIGEST=re.compile(r"[0-9a-f]{64}")
SECRETISH=re.compile(r"-----"+"BEGIN "+r"(?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----|\b(?:gh[pousr]_[A-Za-z0-9]{24,}|github_pat_[A-Za-z0-9_]{30,}|GOCSPX-[A-Za-z0-9_-]{14,})",re.I)

class CaptureDenied(ValueError):pass

def require(ok):
    if not ok:raise CaptureDenied("unsupported or unapproved memory capture")


@dataclass(frozen=True)
class Draft:
    kind: str
    text: str
    source_label: str | None
    digest: str


def _digest(kind,text,label):
    body=json.dumps({"kind":kind,"text":text,"sourceLabel":label},ensure_ascii=False,
                    separators=(",",":"),sort_keys=True).encode("utf-8",errors="strict")
    return sha256(body).hexdigest()


def _plain(text):
    require(type(text) is str and bool(text.strip()))
    try: raw=text.encode("utf-8",errors="strict")
    except UnicodeError:raise CaptureDenied("invalid plain text") from None
    require(1<=len(raw)<=MAX_BYTES)
    require(not any(unicodedata.category(c).startswith("C") and c not in "\n\r\t" for c in text))
    require(not SECRETISH.search(text))
    return text


def _link_reference(text):
    # Store exactly a reviewed HTTPS reference; no DNS, URL resolution, request,
    # redirect, unfurl, login or content fetch. Reject secret-bearing URL shapes
    # and obvious internal names; this is deliberately not a fetch safety check.
    require(type(text) is str and 1<=len(text)<=MAX_LINK and text.isascii()
            and not any(c.isspace() or unicodedata.category(c).startswith("C") for c in text)
            and "\\" not in text and "%" not in text)
    try:u=urlsplit(text)
    except ValueError:raise CaptureDenied("invalid link reference") from None
    require(u.scheme=="https" and bool(u.netloc) and not u.username and not u.password
            and not u.query and not u.fragment and "?" not in text and "#" not in text)
    try:port=u.port
    except ValueError:raise CaptureDenied("invalid link reference") from None
    host=u.hostname or ""
    require(port is None and u.netloc.lower()==host.lower() and bool(DOMAIN.fullmatch(host))
            and not host.endswith((".local",".localhost",".internal",".test",".invalid")))
    try:ipaddress.ip_address(host);raise CaptureDenied("IP link reference not supported")
    except ValueError as error:
        if isinstance(error,CaptureDenied):raise
    # No URL path credential query; suspicious explicit secret-like paths still
    # rejected by the plain-text gate. Preserve literal URL as a reference.
    return "Link reference (content not fetched): "+urlunsplit(("https",host,u.path or "/","",""))


def prepare_drop(kind,payload,*,filename=None,media_type=None):
    """Pure normalization of supplied bytes/text, never opens a path or fetches.

    The first-party UI may stage a user-selected file after an explicit drop.
    Return a draft for visual review only; this has no write side effect.
    """
    if kind=="text":
        require(filename is None and media_type is None)
        text=_plain(payload);label=None
    elif kind=="file":
        require(type(filename) is str and bool(LABEL.fullmatch(filename))
                and type(payload) is bytes and 1<=len(payload)<=MAX_BYTES)
        allowed="text/markdown" if filename.lower().endswith(".md") else "text/plain"
        require(media_type==allowed)
        try:text=_plain(payload.decode("utf-8",errors="strict"))
        except UnicodeError:raise CaptureDenied("invalid UTF-8 text file") from None
        kind="text_file";label=filename
    elif kind=="link":
        require(filename is None and media_type is None)
        text=_plain(_link_reference(payload));kind="link_reference";label=None
    else:raise CaptureDenied("unsupported drop kind")
    return Draft(kind,text,label,_digest(kind,text,label))


def valid_draft(draft):
    try:
        if type(draft) is not Draft or not DIGEST.fullmatch(draft.digest):return False
        if draft.kind=="text":
            expected=prepare_drop("text",draft.text)
        elif draft.kind=="text_file":
            expected=prepare_drop("file",draft.text.encode("utf-8"),filename=draft.source_label,
                media_type="text/markdown" if draft.source_label.lower().endswith(".md") else "text/plain")
        elif draft.kind=="link_reference":
            prefix="Link reference (content not fetched): "
            require(draft.text.startswith(prefix) and draft.source_label is None)
            expected=prepare_drop("link",draft.text[len(prefix):])
        else:return False
        return expected==draft
    except Exception:return False


@dataclass(frozen=True)
class VerifiedWriteRequest:
    """Trusted first-party server proof; never a form/client/MCP boolean.

    The future verifier checks same-origin current authenticated owner session,
    CSRF and actual explicit content review/submit before creating this object.
    """
    account_ref: str
    session_ref: str
    consent_ref: str
    request_id: str
    digest: str
    scope: str
    issued_at: int
    expires_at: int
    explicit_submit_verified: bool


@dataclass(frozen=True)
class WriteConsent:
    """Independent approved one-item write grant, not a read/preview grant."""
    account_ref: str
    session_ref: str
    consent_ref: str
    request_id: str
    digest: str
    mem0_owner: str
    scope: str
    processing: str
    processing_ref: str
    provider_processing_approved: bool
    issued_at: int
    expires_at: int


def valid_request(proof,now):
    return (type(proof) is VerifiedWriteRequest and proof.scope==SCOPE
        and proof.explicit_submit_verified is True
        and all(type(x) is str and OPAQUE.fullmatch(x) for x in
                (proof.account_ref,proof.session_ref,proof.consent_ref,proof.request_id))
        and type(proof.digest) is str and DIGEST.fullmatch(proof.digest)
        and type(proof.issued_at) is int and type(proof.expires_at) is int
        and proof.issued_at <= now < proof.expires_at
        and 0 < proof.expires_at-proof.issued_at <= MAX_PROOF_SECONDS)


def valid_grant(grant,proof,now):
    return (valid_request(proof,now) and type(grant) is WriteConsent
        and grant.scope==SCOPE and grant.processing==PROCESSING
        and type(grant.processing_ref) is str and OPAQUE.fullmatch(grant.processing_ref)
        and grant.provider_processing_approved is True
        and (grant.account_ref,grant.session_ref,grant.consent_ref,grant.request_id,grant.digest)==(
            proof.account_ref,proof.session_ref,proof.consent_ref,proof.request_id,proof.digest)
        and type(grant.mem0_owner) is str and OPAQUE.fullmatch(grant.mem0_owner)
        and type(grant.issued_at) is int and type(grant.expires_at) is int
        and grant.issued_at<=proof.issued_at<proof.expires_at<=grant.expires_at
        and grant.issued_at<=now<grant.expires_at
        and 0 < grant.expires_at-grant.issued_at <= MAX_CONSENT_SECONDS)


class ReceiptLedger:
    """Provider-side durable claim ledger over a supplied private connection.

    No raw content, URL, filename, provider key or body is persisted here. The
    trusted operator must configure an isolated protected SQLite store before
    enabling a real route. A crash/timeout leaving a pending claim cannot cause
    an automatic second add; reconciliation requires owner review.
    """
    def __init__(self,db:sqlite3.Connection):
        if type(db) is not sqlite3.Connection:raise ValueError("private connection required")
        self._db=db
        # A dedicated ledger must never be initialized against an existing
        # Mem0/runtime/user database or an unexpected view/trigger/schema.
        objects=self._db.execute("SELECT type,name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchall()
        require(objects in ([],[("table","waypoint_memory_capture_v1")]))
        if objects:
            columns=self._db.execute("PRAGMA table_info(waypoint_memory_capture_v1)").fetchall()
            require([(r[1],r[2],r[3],r[5]) for r in columns]==[
                ("account","TEXT",1,1),("request_id","TEXT",1,2),("session","TEXT",1,0),
                ("consent","TEXT",1,0),("digest","TEXT",1,0),("owner_binding","TEXT",1,0),
                ("state","TEXT",1,0),("memory_id","TEXT",0,0)])
        self._db.execute("""CREATE TABLE IF NOT EXISTS waypoint_memory_capture_v1(
            account TEXT NOT NULL, request_id TEXT NOT NULL, session TEXT NOT NULL,
            consent TEXT NOT NULL, digest TEXT NOT NULL, owner_binding TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('pending','saved','uncertain','denied')),
            memory_id TEXT, PRIMARY KEY(account,request_id))""")
        self._db.commit()

    @staticmethod
    def owner_binding(grant):
        # Bind the idempotency claim to the exact approved provider owner and
        # processing policy, without retaining raw provider identity.
        return sha256(json.dumps([grant.mem0_owner,grant.processing_ref],separators=(",",":")).encode()).hexdigest()

    def claim(self,proof,grant):
        values=(proof.account_ref,proof.request_id,proof.session_ref,proof.consent_ref,proof.digest,self.owner_binding(grant))
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            row=self._db.execute("""SELECT session,consent,digest,owner_binding,state
                FROM waypoint_memory_capture_v1 WHERE account=? AND request_id=?""",values[:2]).fetchone()
            if row is not None:
                if row[:4]!=values[2:]:return "conflict"
                return "uncertain" if row[4]=="pending" else row[4]
            # A fresh client request/consent must not accidentally duplicate
            # an unresolved write of the exact same draft in the same owner
            # and fixed processing binding. Ledger digest metadata only; no
            # real Mem0 list/search/read. Reconciliation is separately vetted.
            unresolved=self._db.execute("""SELECT 1 FROM waypoint_memory_capture_v1
                WHERE account=? AND digest=? AND owner_binding=? AND state IN ('pending','uncertain') LIMIT 1""",
                (values[0],values[4],values[5])).fetchone()
            if unresolved is not None:return "uncertain"
            self._db.execute("""INSERT INTO waypoint_memory_capture_v1
                (account,request_id,session,consent,digest,owner_binding,state)
                VALUES(?,?,?,?,?,?,'pending')""",values)
            return "claimed"

    def finish(self,proof,grant,state,memory_id=None):
        require(state in ("saved","uncertain","denied"))
        require((state=="saved" and type(memory_id) is str and bool(UUID.fullmatch(memory_id)))
                or (state!="saved" and memory_id is None))
        with self._db:
            cursor=self._db.execute("""UPDATE waypoint_memory_capture_v1 SET state=?,memory_id=?
                WHERE account=? AND request_id=? AND session=? AND consent=? AND digest=? AND owner_binding=? AND state='pending'""",
                (state,memory_id,proof.account_ref,proof.request_id,proof.session_ref,proof.consent_ref,proof.digest,self.owner_binding(grant)))
            require(cursor.rowcount==1)


class PinnedMem0DirectWriter:
    """Trusted Mem0-side narrow writer, no generic model-controlled add.

    Official OSS add(messages,user_id,metadata,infer=False) is the intended
    primitive. Verify exact installed version/result and processing destination
    before activation; any unknown shape fails closed. One add, then a
    point-confirmation of that *new* ID only, not broad search/list.
    """
    def __init__(self, add_one: Callable, get_one: Callable, *, processing_ref: str):
        if (not callable(add_one) or not callable(get_one) or type(processing_ref) is not str
                or not OPAQUE.fullmatch(processing_ref)):raise ValueError("trusted writer and approved processing binding required")
        self.processing_ref=processing_ref
        self._add=add_one
        self._get=get_one
    def write(self,draft,grant,check_current):
        require(check_current() and grant.processing_ref==self.processing_ref)
        meta={"waypoint_source_kind":draft.kind,"waypoint_ingest_digest":draft.digest}
        # No path or filename retention in this first pass. The approved draft
        # includes display label to bind the owner's review, not to save it.
        result=self._add([{"role":"user","content":draft.text}],user_id=grant.mem0_owner,
                         metadata=meta,infer=False)
        require(check_current())
        require(type(result) is dict and type(result.get("results")) is list and len(result["results"])==1)
        item=result["results"][0]
        require(type(item) is dict and item.get("event")=="ADD"
                and type(item.get("id")) is str and bool(UUID.fullmatch(item["id"])))
        mid=item["id"];record=self._get(mid)
        require(check_current())
        require(type(record) is dict and record.get("id")==mid and record.get("user_id")==grant.mem0_owner
                and record.get("memory")==draft.text and type(record.get("metadata")) is dict
                and record["metadata"].get("waypoint_ingest_digest")==draft.digest
                and record["metadata"].get("waypoint_source_kind")==draft.kind)
        return mid


class MemoryCapture:
    """No listener, no route, no activation by default."""
    def __init__(self, resolve_current: Callable | None = None,
                 ledger: ReceiptLedger | None = None,
                 writer: PinnedMem0DirectWriter | None = None, *, enabled=False,clock=utc_now):
        self._resolve=resolve_current;self._ledger=ledger;self._writer=writer;self._clock=clock
        self._enabled=enabled is True
        if self._enabled and (not callable(resolve_current) or type(ledger) is not ReceiptLedger
                              or type(writer) is not PinnedMem0DirectWriter):
            raise ValueError("approved dedicated write dependencies required")

    def _current(self,proof):
        require(valid_request(proof,self._clock()))
        grant=self._resolve(proof)
        require(valid_grant(grant,proof,self._clock()))
        return grant

    def capture(self,draft,proof):
        # Generic status/count only; never output raw draft/password/URL or
        # provider error/owner/ID. The operator may reconcile uncertain claims.
        if not self._enabled:return {"status":"unavailable","count":0}
        if not valid_draft(draft):return {"status":"denied","count":0}
        try:
            require(valid_request(proof,self._clock()) and proof.digest==draft.digest)
            grant=self._current(proof)
            require(grant.processing_ref==self._writer.processing_ref)
            claim=self._ledger.claim(proof,grant)
        except Exception:return {"status":"denied","count":0}
        if claim=="saved":return {"status":"saved","count":1}
        if claim=="uncertain":return {"status":"uncertain","count":0}
        if claim!="claimed":return {"status":"denied","count":0}
        def current():
            try:return self._current(proof)==grant
            except Exception:return False
        if not current():
            try:self._ledger.finish(proof,grant,"denied")
            except Exception:pass
            return {"status":"denied","count":0}
        try:
            mid=self._writer.write(draft,grant,current)
            require(current())
            self._ledger.finish(proof,grant,"saved",mid)
            return {"status":"saved","count":1}
        except Exception:
            # An add may have committed before the response failed. Never
            # retry automatically or delete unknown records.
            try:self._ledger.finish(proof,grant,"uncertain")
            except Exception:pass
            return {"status":"uncertain","count":0}
