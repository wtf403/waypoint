"""Ephemeral provider-owned selection and replay fence; strictly source-only.

A vetted transport must validate its dedicated peer and signed exact action,
body/nonce/expiry BEFORE creating these objects or using sealed authorities.
No HTTP parsing, route, key access, provider query or stored account data.
"""
from dataclasses import dataclass
import re, threading
from .provider_binding import ProviderBindingPolicy, _policy_valid
from ..recent.provider_recent import (SCOPE,WINDOWS,MAX_ROWS,MAX_CONSENT,MAX_PROOF,OPAQUE,
    RecentConsent, VerifiedRecentRequest,valid_consent,valid_request,utc_now)

NONCE = re.compile(r"[A-Za-z0-9_-]{43}")
REPLAY_CAPACITY=64

def _opaque(*v):
    return all(type(x) is str and OPAQUE.fullmatch(x) for x in v)

def _nonce(x):
    return type(x) is str and bool(NONCE.fullmatch(x))

@dataclass(frozen=True)
class VerifiedControl:
    # Only a trusted post-signature, exact-action decoder may construct this.
    action: str
    account_ref: str
    session_ref: str
    consent_ref: str
    store_ref: str
    scope: str
    window_days: int
    decision_at: int
    expires_at: int
    nonce: str
    proof_issued_at: int
    proof_expires_at: int

class ProviderConsentLease:
    """One short approval, no durable authority, no owner principal catalogue."""
    def __init__(self,policy=None,*,approved=False,control_authority=None,read_authority=None,clock=utc_now):
        self._policy=policy;self._clock=clock;self._lock=threading.RLock()
        self._enabled=(approved is True and _policy_valid(policy)
             and control_authority is not None and read_authority is not None
             and control_authority is not read_authority)
        self._control=control_authority;self._read=read_authority
        self._grant=None;self._nonces={};self._admitted=None
    def _consume(self,channel,nonce,expiry,now):
        self._nonces={n:t for n,t in self._nonces.items() if now<t}
        key=(channel,nonce)
        if key in self._nonces or len(self._nonces)>=REPLAY_CAPACITY:return False
        self._nonces[key]=expiry
        return True
    def _valid_control(self,decision,now):
        p=self._policy
        return (self._enabled and type(decision) is VerifiedControl and decision.action in ("approve","revoke")
            and decision.account_ref==p.account_ref and decision.store_ref==p.store_ref
            and decision.scope==SCOPE and _opaque(decision.session_ref,decision.consent_ref)
            and _nonce(decision.nonce) and type(decision.window_days) is int and decision.window_days in WINDOWS
            and all(type(x) is int for x in (decision.decision_at,decision.expires_at,decision.proof_issued_at,decision.proof_expires_at))
            and decision.proof_issued_at<=now<decision.proof_expires_at
            and 0<decision.proof_expires_at-decision.proof_issued_at<=MAX_PROOF
            and 0<decision.expires_at-decision.decision_at<=MAX_CONSENT
            and decision.decision_at<=decision.proof_issued_at)
    def control(self,authority,decision):
        if not self._enabled or authority is not self._control:return False
        with self._lock:
            now=self._clock()
            if not self._valid_control(decision,now):return False
            if not self._consume("control",decision.nonce,max(decision.expires_at,decision.proof_expires_at),now):return False
            if decision.action=="approve":
                if not now<decision.expires_at or decision.proof_expires_at>decision.expires_at:return False
                # A delayed signed approval must never overwrite an existing
                # newer active consent. First-party authority revokes first.
                if self._grant is not None and self._grant.expires_at>now:return False
                if not self._consume("consent",decision.consent_ref,decision.expires_at,now):return False
                self._admitted=None
                self._grant=RecentConsent(decision.account_ref,decision.session_ref,decision.consent_ref,
                    self._policy.mem0_owner,self._policy.store_ref,SCOPE,decision.window_days,
                    MAX_ROWS,True,decision.decision_at,decision.expires_at)
                return True
            grant=self._grant
            # Exact revoke only, including stale/expired idempotent disconnect.
            if grant is None:return True
            if (grant.account_ref,grant.session_ref,grant.consent_ref,grant.window_days,grant.issued_at,grant.expires_at)!=(
                decision.account_ref,decision.session_ref,decision.consent_ref,decision.window_days,decision.decision_at,decision.expires_at):
                return False
            self._grant=None;self._admitted=None;return True
    def admit_read(self,authority,nonce,request):
        """Consume a verified read envelope once; resolver remains re-checkable."""
        if not self._enabled or authority is not self._read or not _nonce(nonce):return False
        with self._lock:
            now=self._clock()
            if not valid_request(request,now) or not valid_consent(self._grant,request,now):return False
            if self._admitted is not None and valid_request(self._admitted,now):return False
            if not self._consume("read",nonce,request.expires_at,now):return False
            self._admitted=request
            return True
    def finish_read(self,authority,request):
        with self._lock:
            if authority is self._read and self._admitted is request:self._admitted=None
    def resolve_current(self,request):
        """Only called by the trusted provider's internal adapter."""
        with self._lock:
            if not self._enabled or self._admitted is not request or not valid_consent(self._grant,request,self._clock()):return None
            return self._grant
    def close(self):
        with self._lock:
            self._grant=None;self._admitted=None;self._enabled=False;self._nonces.clear()
