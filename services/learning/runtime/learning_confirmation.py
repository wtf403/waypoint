"""FUTURE owner-authenticated create confirmation, source-only, no HTTP routes.

Current MCP Apps host supplies no verified human-submit receipt. An app-only
tool can prepare a proposal (no library mutation), then the owner explicitly
confirms in a normal first-party browser page. All context arguments below
are trusted server-side authority objects, never decoded from tool JSON.
No actual provider, credential, real filesystem state or listener is opened.
"""
from __future__ import annotations
from dataclasses import dataclass
from hashlib import sha256
from html import escape
from threading import RLock
import hmac,re,secrets,time
try:
    from .learning_store import LearningError,LearningStore,VerifiedOwnerContext,READ,WRITE,canonical,ident,need,_normalize
except ImportError:
    from learning_store import LearningError,LearningStore,VerifiedOwnerContext,READ,WRITE,canonical,ident,need,_normalize

ORIGIN="https://waypoint.403.wtf"
# Future reviewed first-party GET/POST page path. Never exposed now.
CONFIRM_PATH="/learning/confirm/"
ALLOWED=frozenset(("create_folder","create_item"))
SELECTOR=re.compile(r"[A-Za-z0-9_-]{32}")
CSRF=re.compile(r"[A-Za-z0-9_-]{43}")
MAX_PER_OWNER=12
MAX_TOTAL=64
TTL=240
HEADERS={"cache-control":"no-store","referrer-policy":"no-referrer",
         "content-security-policy":"default-src 'none'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
         "x-content-type-options":"nosniff","x-frame-options":"DENY"}

@dataclass(frozen=True)
class VerifiedAppProposalGrant:
    owner_ref:str
    app_session_ref:str
    client_ref:str
    scopes:frozenset[str]
    expires_at:int
    # Only verified issuer/audience/subject/SID/exact app client and bearer
    # route binding from the existing server OAuth introspection.
    verified_app_bearer:bool=False

@dataclass(frozen=True)
class VerifiedBrowserOwner:
    owner_ref:str
    browser_session_ref:str
    # Only after auth.getSession + exact current GitHub owner relation, not
    # arbitrary cookies, headers or a user-submitted owner/session ID.
    verified_github_owner:bool=False

def digest(text):return sha256(text.encode()).hexdigest()
def nonce_digest(s):return digest("waypoint-learning-confirmation-v1\0"+s)

class ConfirmationBroker:
    """Bounded ephemeral proposals. Owner restart loses pending proposals;
    persistent SQLite exact request receipts prevent duplicate committed creates.
    """
    def __init__(self,store,expected_client_ref,verify_current_write_consent,*,clock=time.time):
        need(type(store) is LearningStore and ident(expected_client_ref) and callable(verify_current_write_consent),"unauthorized")
        self._store=store;self._client=expected_client_ref
        # Future actual trusted adapter MUST verify exact current owner/app
        # write scope via supported OAuth provider authority, not merely this
        # stored proposal or a caller flag. Failure/unknown => deny.
        self._verify=verify_current_write_consent;self._clock=clock;self._lock=RLock();self._proposals={}
    def _now(self):return int(self._clock())
    def _owner(self,owner):
        need(type(owner) is VerifiedBrowserOwner and owner.verified_github_owner is True and
             ident(owner.owner_ref) and ident(owner.browser_session_ref),"unauthorized")
        return owner.owner_ref
    def _grant(self,grant,now):
        need(type(grant) is VerifiedAppProposalGrant and grant.verified_app_bearer is True and
             ident(grant.owner_ref) and ident(grant.app_session_ref) and grant.client_ref==self._client and
             type(grant.scopes) is frozenset and {READ,WRITE}.issubset(grant.scopes) and
             type(grant.expires_at) is int and grant.expires_at>now,"unauthorized")
    def _purge(self,now):
        for k in list(self._proposals):
            if self._proposals[k]["expiry"]<=now:del self._proposals[k]
    def _get(self,selector,owner,now):
        need(type(selector) is str and SELECTOR.fullmatch(selector) is not None,"unavailable")
        p=self._proposals.get(selector)
        need(p is not None and p["owner"]==self._owner(owner) and p["expiry"]>now,"unavailable")
        return p
    def _still_authorized(self,p,owner):
        try:
            ok=self._verify(p["owner"],p["client"],p["app_session"],owner.browser_session_ref)
        except Exception:ok=False
        need(ok is True,"unauthorized")
    def _read_context(self,p):
        # Scope only existing verified app owner read; no browser-based reads or writes.
        return VerifiedOwnerContext(p["owner"],p["app_session"],frozenset((READ,)),True,True,False,False,transport="mcp-bearer")
    def _folder(self,p):
        item=p["payload"]
        if p["action"]!="create_item":return None
        rows=self._store.list(self._read_context(p))["folders"]
        match=[r for r in rows if r["id"]==item["folderId"]]
        need(len(match)==1,"not_found")
        return match[0]

    def prepare_create(self,grant,action,payload,request_id):
        """Proposed app-only MCP tool; DOES NOT call store.prepare or commit."""
        now=self._now();self._grant(grant,now)
        need(type(action) is str and action in ALLOWED and ident(request_id))
        normalized=_normalize(action,payload);action_hash=canonical(action,normalized)
        with self._lock:
            self._purge(now)
            matches=[(k,p) for k,p in self._proposals.items() if p["owner"]==grant.owner_ref and p["request"]==request_id]
            if matches:
                k,p=matches[0]
                need((p["client"],p["app_session"],p["action"],p["digest"])==(grant.client_ref,grant.app_session_ref,action,action_hash),"request_conflict")
                if p["state"]=="done":return {"status":"already_committed","receipt":dict(p["receipt"])}
                if p["state"]=="pending":
                    return {"status":"confirmation_required","confirmationUrl":ORIGIN+CONFIRM_PATH+k,"expiresInMs":1000*(p["expiry"]-now)}
                need(p["state"]=="failed","unavailable")
                del self._proposals[k]
            need(len(self._proposals)<MAX_TOTAL and sum(p["owner"]==grant.owner_ref for p in self._proposals.values())<MAX_PER_OWNER,"limit")
            selector=secrets.token_urlsafe(24)
            expires=min(now+TTL,grant.expires_at)
            proposal={"owner":grant.owner_ref,"client":grant.client_ref,"app_session":grant.app_session_ref,
                      "request":request_id,"action":action,"payload":normalized,"digest":action_hash,
                      "expiry":expires,"state":"pending"}
            proposal["folder"]=self._folder(proposal) # exact selected owned folder, no external reads
            self._proposals[selector]=proposal
            # Locator is not an auth capability: verified owner session + exact
            # POST/CSRF/current scope still required. No payload or token in URL.
            return {"status":"confirmation_required","confirmationUrl":ORIGIN+CONFIRM_PATH+selector,"expiresInMs":1000*(expires-now)}

    def view(self,selector,owner):
        """Future owner-only first-party GET, issue single-session CSRF field."""
        now=self._now()
        with self._lock:
            p=self._get(selector,owner,now);self._still_authorized(p,owner)
            if p["state"]=="done":return {"status":"saved","receipt":dict(p["receipt"])}
            need(p["state"]=="pending","unavailable")
            if p["action"]=="create_item":need(self._folder(p)==p["folder"],"conflict")
            csrf=secrets.token_urlsafe(32)
            p["csrf_hash"]=nonce_digest(csrf);p["browser_session"]=owner.browser_session_ref
            return {"status":"confirm","selector":selector,"csrf":csrf,"action":p["action"],
                    "preview":dict(p["payload"]),"folderTitle":p["folder"]["title"] if p["folder"] else None}

    def confirm(self,selector,owner,*,origin,content_type,fields):
        """Future normal first-party POST. No client-submitted payload or owner."""
        need(origin==ORIGIN and content_type=="application/x-www-form-urlencoded","unauthorized")
        need(type(fields) is dict and set(fields)=={"csrf","decision"} and fields["decision"] in ("confirm","cancel"))
        csrf=fields["csrf"];need(type(csrf) is str and CSRF.fullmatch(csrf) is not None,"unauthorized")
        now=self._now()
        with self._lock:
            p=self._get(selector,owner,now)
            need(p.get("browser_session")==owner.browser_session_ref and type(p.get("csrf_hash")) is str and
                 hmac.compare_digest(p["csrf_hash"],nonce_digest(csrf)),"unauthorized")
            self._still_authorized(p,owner)
            if p["state"]=="done":
                need(fields["decision"]=="confirm","unavailable")
                return {"status":"already_committed","receipt":dict(p["receipt"])}
            need(p["state"]=="pending","unavailable")
            if fields["decision"]=="cancel":
                del self._proposals[selector];return {"status":"cancelled"}
            # Exact immutable proposal and folder identity/version clicked by
            # owner. No URL navigation, fetch, rename, delete, bulk or arbitrary payload.
            if p["action"]=="create_item":need(self._folder(p)==p["folder"],"conflict")
            # After explicit owner-authenticated, same-origin, CSRF-bound
            # confirmation, mint internal CREATE-ONLY context. Never pretend
            # this is a generic MCP bearer or accept caller submit booleans.
            session=digest("waypoint-learning-owner-create-v1\0"+p["app_session"]+"\0"+owner.browser_session_ref)
            context=VerifiedOwnerContext(p["owner"],session,frozenset((READ,WRITE)),True,True,True,False,transport="owner-confirmation")
            # Consume the form before attempting the transaction. An uncertain
            # failure cannot repeat a write through this form; a new proposal
            # with the same exact request ID can recover a durable receipt.
            p["state"]="confirming"
            try:
                prep=self._store.prepare(context,p["action"],p["payload"],p["request"])
                if prep["status"]=="already_committed":
                    receipt=prep["receipt"]
                else:
                    data=self._store.commit(context,p["action"],p["payload"],p["request"],prep["confirmation"])
                    row=data.get("folder") or data.get("item")
                    if data["status"]=="already_committed":receipt=data["receipt"]
                    else:receipt={"status":"created","resourceType":"folder" if p["action"]=="create_folder" else "item","resourceId":row["id"],"version":row["version"]}
            except Exception:
                p["state"]="failed"
                raise
            finally:
                # Retain no raw titles/URLs after a completed/uncertain attempt.
                p.pop("payload",None);p.pop("folder",None)
            p["state"]="done";p["receipt"]=receipt
            return {"status":"created","receipt":dict(receipt)}

def render_confirmation(view):
    """Escaped, script-free first-party page HTML. No external link in markup.
    Future route must send HEADERS, require verified owner, reject malformed
    URL/duplicate form fields and parse exact bounded form body before broker.
    """
    need(type(view) is dict and view.get("status")=="confirm" and SELECTOR.fullmatch(view.get("selector","")) is not None and
         CSRF.fullmatch(view.get("csrf","")) is not None and view["action"] in ALLOWED)
    p=view["preview"];title=escape(p["title"])
    if view["action"]=="create_folder":
        body=f"<p>Folder: <strong>{title}</strong></p>"
        heading="Create folder"
    else:
        folder=escape(view["folderTitle"]);url=escape(p["url"]);kind=escape(p["kind"])
        heading="Add "+kind
        body=f"<p>Folder: {folder}</p><p>Title: <strong>{title}</strong></p><p>URL: <bdi>{url}</bdi></p>"
    selector=view["selector"];csrf=view["csrf"]
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{heading} · Waypoint</title><main><h1>{heading}</h1>{body}'
            f'<form method="post" action="{CONFIRM_PATH}{selector}"><input type="hidden" name="csrf" value="{csrf}">'
            f'<button name="decision" value="confirm" type="submit">{heading}</button> '
            '<button name="decision" value="cancel" type="submit">Cancel</button></form></main></html>')

def bind_confirmation(store=None,*,expected_client_ref=None,verify_current_write_consent=None,clock=time.time):
    """Default off. No owner provider adapter or route is registered here."""
    if store is None:return None
    return ConfirmationBroker(store,expected_client_ref,verify_current_write_consent,clock=clock)
