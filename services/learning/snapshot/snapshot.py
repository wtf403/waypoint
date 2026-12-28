"""Unregistered, owner-scoped Learning snapshot seam. No route or auth minting.

The caller supplies the existing verified Learning grant only after authority
checks. Widget tokens, Apple identifiers, raw request claims and proposal-only
confirmation contexts cannot become Learning grants here.
"""
from __future__ import annotations
import hashlib
import json
import re

from learning_store import LearningStore, VerifiedOwnerContext

CURSOR=re.compile(r"[0-9a-f]{64}")
MAX_ENCODED=8*1024*1024
KIND="waypoint.learning.snapshot"
INVALID={"schemaVersion":1,"kind":KIND,"status":"unavailable"}

def encoded(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")

def read_snapshot(store:LearningStore,grant:VerifiedOwnerContext,known_cursor:str|None=None):
    # Always re-read through the existing verified owner/session and current
    # storage bounds. A cursor is never an authorization or an existence oracle.
    if known_cursor is not None and (type(known_cursor) is not str or not CURSOR.fullmatch(known_cursor)):
        return dict(INVALID)
    try:
        snapshot=store.list(grant)
        metadata={k:snapshot[k] for k in ("observedAt","expiresInMs")}
        rows={k:snapshot[k] for k in ("folders","items")}
        if snapshot["status"]!="ready" or snapshot["schemaVersion"]!=1:
            return dict(INVALID)
        # Fingerprint complete current materialized view, not a mutation cursor:
        # intended for conditional revalidation, not event delivery/offline edits.
        # Scope to both verified owner and verified session to avoid cross-surface
        # cache reuse. No owner/session/token or private data in diagnostics.
        body=encoded([KIND,1,grant.owner_ref,grant.session_ref,rows])
        if len(body)>MAX_ENCODED:
            return dict(INVALID)
        cursor=hashlib.sha256(body).hexdigest()
        result={"schemaVersion":1,"kind":KIND,**metadata,"cursor":cursor}
        if known_cursor==cursor:
            return {**result,"status":"unchanged"}
        ready={**result,"status":"ready",**rows}
        return ready if len(encoded(ready))<=MAX_ENCODED else dict(INVALID)
    except Exception:
        return dict(INVALID)
