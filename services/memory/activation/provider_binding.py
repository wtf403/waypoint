"""Optional same-process binding for the pinned private Mem0 gateway.

Not installed or registered by this module. A separate vetted narrow transport
must verify identities, exact action/nonce and signatures before calling this
adapter or supplying a current consent resolver. No owner token/DB path input.
"""
from dataclasses import dataclass
import time
from ..recent.provider_recent import (
    ProviderRecentPreview, QdrantOrderedRecentMetadata, RecentConsent,
    VerifiedRecentRequest, SCOPE, OPAQUE, utc_now, valid_request, valid_consent
)

# The current pinned service source uses this fixed embedded collection.
COLLECTION = "private_memories"
UNAVAILABLE = {"status": "unavailable"}

@dataclass(frozen=True)
class ProviderBindingPolicy:
    account_ref: str
    mem0_owner: str
    store_ref: str
    scope: str

def _id(x):
    return type(x) is str and bool(OPAQUE.fullmatch(x))

def _policy_valid(policy):
    return (type(policy) is ProviderBindingPolicy and
            all(_id(x) for x in (policy.account_ref, policy.mem0_owner, policy.store_ref))
            and policy.scope == SCOPE)

class DisabledRecentBinding:
    def recent(self, request):
        return dict(UNAVAILABLE)

def compose_recent(*, approved=False, policy=None, gateway=None,
                   memory=None, resolve_current=None, clock=utc_now,
                   monotonic=time.monotonic):
    """Bind only inside the already running provider after separate approval.

    Fixed existing gateway/memory relationship, same RLock used by ALL
    existing operations. Do not initialize a second Qdrant/Memory object,
    open its path externally, add a general op, or reuse owner API tokens.
    A disabled/unready binding never accesses the memory object.
    """
    if approved is not True:
        return DisabledRecentBinding()
    try:
        if not _policy_valid(policy) or not callable(resolve_current):
            return DisabledRecentBinding()
        if (gateway._memory is not memory or policy.mem0_owner not in gateway._owners
                or memory.vector_store.collection_name != COLLECTION
                or not callable(memory.vector_store.client.scroll)
                or not callable(memory.get)
                or not callable(gateway._lock.acquire)
                or not callable(gateway._lock.release)):
            return DisabledRecentBinding()
        ordered = QdrantOrderedRecentMetadata(memory.vector_store.client.scroll,
                    collection_name=COLLECTION,store_ref=policy.store_ref,monotonic=monotonic)
        def resolve(proof):
            if not valid_request(proof,clock()) or proof.account_ref!=policy.account_ref:
                return None
            grant=resolve_current(proof)
            if (type(grant) is not RecentConsent or grant.mem0_owner!=policy.mem0_owner
                    or grant.store_ref!=policy.store_ref or not valid_consent(grant,proof,clock())):
                return None
            return grant
        reader=ProviderRecentPreview(resolve,ordered.read,memory.get,
                    enabled=True,clock=clock,monotonic=monotonic)
        class Binding:
            def recent(self,proof):
                try:
                    if type(proof) is not VerifiedRecentRequest or resolve(proof) is None:
                        return dict(UNAVAILABLE)
                    # Do not wait behind a general operation or queue arbitrary
                    # requests. RLock permits existing serial operation semantics.
                    if not gateway._lock.acquire(blocking=False):
                        return dict(UNAVAILABLE)
                    try:
                        return reader.recent(proof)
                    finally:
                        gateway._lock.release()
                except Exception:
                    return dict(UNAVAILABLE)
        return Binding()
    except Exception:
        return DisabledRecentBinding()
