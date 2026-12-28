"""Default-off, same-process explicit save binding for existing private Mem0.

No route, listener, credential, namespace discovery, user store path, grant
minting, autonomous capture or general Gateway API. A separate trusted
owner authority/transport must deliver exact current per-item consent and
proof. Reuse existing capture implementation, same Memory and Gateway lock.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
from .ingestion import (MemoryCapture, PinnedMem0DirectWriter, ReceiptLedger,
                        WriteConsent, VerifiedWriteRequest, SCOPE, PROCESSING,
                        valid_request, valid_grant)
from ..recent.provider_recent import OPAQUE,utc_now

COLLECTION="private_memories"
LOCAL_MODEL="sentence-transformers/all-MiniLM-L6-v2@1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
UNAVAILABLE={"status":"unavailable","count":0}
DENIED={"status":"denied","count":0}

@dataclass(frozen=True)
class CaptureBindingPolicy:
    account_ref:str
    mem0_owner:str
    store_ref:str
    scope:str
    local_processing_approved:bool=False

def _opaque(value):
    return type(value) is str and bool(OPAQUE.fullmatch(value))

def _policy_valid(policy):
    return (type(policy) is CaptureBindingPolicy and
            all(_opaque(x) for x in (policy.account_ref,policy.mem0_owner,policy.store_ref))
            and policy.scope==SCOPE and policy.local_processing_approved is True)

def processing_binding_ref(policy):
    """Internal stable policy reference, not an owner identifier or grant.

    Bind a reviewed processing decision and durable receipt to exact owner,
    collection binding and approved local embedder/source. The actual
    provider must separately attest active verified processing at runtime.
    """
    if not _policy_valid(policy):raise ValueError("capture policy unavailable")
    fields=[PROCESSING,LOCAL_MODEL,COLLECTION,policy.account_ref,policy.mem0_owner,policy.store_ref]
    return "mem0-capture-v1:"+sha256(json.dumps(fields,separators=(",",":")).encode()).hexdigest()

class DisabledCaptureBinding:
    available=False
    def capture(self,draft,proof):return dict(UNAVAILABLE)

def compose_capture(*,approved=False,policy=None,gateway=None,memory=None,
                    ledger=None,resolve_current=None,verify_processing=None,
                    clock=utc_now):
    """Bind only inside an independently approved existing Mem0 process.

    The caller is trusted provider startup code, never HTTP or plugin input.
    verify_processing is a trusted local attestation of the precise current
    processing target (same pinned model/collection, no remote inference or
    telemetry, no content debug log); must be reviewed separately and
    re-checkable without reading memory content. A disabled/unready binding
    has no provider or ledger access. Owner membership is only a guard:
    protected policy must have independently verified the actual relation.
    """
    if approved is not True:return DisabledCaptureBinding()
    try:
        if (not _policy_valid(policy) or type(ledger) is not ReceiptLedger or
                not callable(resolve_current) or not callable(verify_processing) or
                not callable(clock)):
            return DisabledCaptureBinding()
        if (gateway._memory is not memory or policy.mem0_owner not in gateway._owners or
                memory.vector_store.collection_name!=COLLECTION or
                not callable(memory.add) or not callable(memory.get) or
                not callable(gateway._lock.acquire) or not callable(gateway._lock.release)):
            return DisabledCaptureBinding()
        ref=processing_binding_ref(policy)
        if verify_processing(memory,ref) is not True:return DisabledCaptureBinding()
        def resolve(proof):
            # Untrusted client does not choose provider owner or processing
            # destination, nor turn a recent/selected read proof into a save.
            if not valid_request(proof,clock()) or proof.account_ref!=policy.account_ref:
                return None
            if verify_processing(memory,ref) is not True:return None
            grant=resolve_current(proof)
            if (type(grant) is not WriteConsent or grant.mem0_owner!=policy.mem0_owner or
                grant.processing_ref!=ref or not valid_grant(grant,proof,clock())):
                return None
            return grant
        writer=PinnedMem0DirectWriter(memory.add,memory.get,processing_ref=ref)
        route=MemoryCapture(resolve,ledger,writer,enabled=True,clock=clock)
        class Binding:
            available=True # configured boundary, NO data permission by itself
            def capture(self,draft,proof):
                try:
                    if (type(proof) is not VerifiedWriteRequest or
                        not valid_request(proof,clock()) or proof.account_ref!=policy.account_ref):
                        return dict(DENIED)
                    # Use the exact old provider lock shared with all normal
                    # operations and recent reads. No wait/queue or separate
                    # writer against embedded Qdrant. Caller-provided private
                    # ledger connection must be usable on receiver worker
                    # thread and exclusive to this binding; lock serializes it.
                    if not gateway._lock.acquire(blocking=False):return dict(UNAVAILABLE)
                    try:return route.capture(draft,proof)
                    finally:gateway._lock.release()
                except Exception:return dict(UNAVAILABLE)
        return Binding()
    except Exception:return DisabledCaptureBinding()
