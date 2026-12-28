"""Explicit owner-selected Mem0 read seam. No credentials, DBs, HTTP client or grant store.

The owner selection must come from a future verified first-party consent authority.
Do not use Mem0's general credential/API in Waypoint; the point reader below lives
on the trusted Mem0 side. Defaults expose no selected records or previews.
"""
from dataclasses import dataclass
from typing import Callable
try:
    from .memory_preview import (OPAQUE, MAX_SELECTED, PreviewGrant, PreviewUnavailable,
        SelectedPreviewProvider, valid_ids, utc_now, preview_result)
except ImportError:
    from memory_preview import (OPAQUE, MAX_SELECTED, PreviewGrant, PreviewUnavailable,
        SelectedPreviewProvider, valid_ids, utc_now, preview_result)

METADATA = "memory.metadata_selected"
PREVIEW = "memory.preview_selected"
MAX_SELECTION_SECONDS = 300
MAX_REQUEST_SECONDS = 30


@dataclass(frozen=True)
class VerifiedMemoryRequest:
    """Only the internal gateway verifier may construct this per-request proof."""
    account_ref: str
    session_ref: str
    consent_ref: str
    scope: str
    issued_at: int
    expires_at: int


@dataclass(frozen=True)
class OwnerSelection:
    """A current owner-approved selection, resolved on the trusted side."""
    account_ref: str
    session_ref: str
    consent_ref: str
    mem0_owner: str
    selected_ids: tuple[str, ...]
    scopes: frozenset[str]
    issued_at: int
    expires_at: int


def valid_request(request, now, scope):
    return (
        type(request) is VerifiedMemoryRequest
        and all(type(i) is str and OPAQUE.fullmatch(i)
                for i in (request.account_ref, request.session_ref, request.consent_ref))
        and scope in (METADATA, PREVIEW) and request.scope == scope
        and type(request.issued_at) is int and type(request.expires_at) is int
        and request.issued_at <= now < request.expires_at
        and 0 < request.expires_at - request.issued_at <= MAX_REQUEST_SECONDS
    )


def valid_selection(grant, request, now, scope):
    return (
        valid_request(request, now, scope)
        and type(grant) is OwnerSelection
        and all(type(i) is str and OPAQUE.fullmatch(i) for i in (
            grant.account_ref, grant.session_ref, grant.consent_ref, grant.mem0_owner))
        and (grant.account_ref, grant.session_ref, grant.consent_ref) == (
            request.account_ref, request.session_ref, request.consent_ref)
        and type(grant.scopes) is frozenset
        and grant.scopes in (frozenset((METADATA,)), frozenset((METADATA, PREVIEW)))
        and scope in grant.scopes
        and type(grant.selected_ids) is tuple and valid_ids(grant.selected_ids)
        and type(grant.issued_at) is int and type(grant.expires_at) is int
        and grant.issued_at <= now < grant.expires_at
        and grant.issued_at <= request.issued_at < request.expires_at <= grant.expires_at
        and 0 < grant.expires_at-grant.issued_at <= MAX_SELECTION_SECONDS
    )


def unavailable_metadata():
    return {"state": "unavailable"}


def selected_metadata(grant):
    # This projects only the already explicitly selected IDs from the consent
    # record. It does not even check or enumerate the underlying Mem0 store.
    return {"state": "ready", "schemaVersion": 1,
            "items": [{"id": i} for i in grant.selected_ids]}


class ProviderSelectedMemoryRoute:
    """Trusted provider-side implementation. Never install this point reader
    or a general Mem0 client in Waypoint. This class creates/mints no grants.
    """
    def __init__(self, resolve_current: Callable, get_one: Callable | None = None,
                 *, clock=utc_now):
        if not callable(resolve_current) or (get_one is not None and not callable(get_one)):
            raise ValueError("trusted selection resolver required")
        self._resolve = resolve_current
        self._point_read = get_one
        self._clock = clock

    def _current(self, request, scope):
        if not valid_request(request, self._clock(), scope):
            raise PreviewUnavailable()
        grant = self._resolve(request)
        if not valid_selection(grant, request, self._clock(), scope):
            raise PreviewUnavailable()
        return grant

    def metadata(self, request):
        try:
            grant = self._current(request, METADATA)
            result = selected_metadata(grant)
            if self._current(request, METADATA) != grant:
                raise PreviewUnavailable()
            return result
        except Exception:
            return unavailable_metadata()

    def can_preview(self, request):
        # Catalog authorization checks current consent only, no record access.
        if self._point_read is None:
            return False
        try:
            return self._current(request, PREVIEW) is not None
        except Exception:
            return False

    def preview(self, request, ids):
        if self._point_read is None or not valid_ids(ids):
            raise PreviewUnavailable()
        try:
            grant = self._current(request, PREVIEW)
            selection = tuple(ids)
            if selection != grant.selected_ids:
                raise PreviewUnavailable()
            # The existing trusted Mem0-side point reader re-checks the
            # consent and exact returned owner/record ID before each release.
            # Keep account, session and selection bound to this read.
            def current_preview():
                current = self._current(request, PREVIEW)
                if current != grant:
                    raise PreviewUnavailable()
                return PreviewGrant(current.account_ref, current.mem0_owner,
                    current.consent_ref, PREVIEW, current.selected_ids,
                    current.issued_at, current.expires_at)
            reader = SelectedPreviewProvider(lambda: request.account_ref,
                current_preview, self._point_read, clock=self._clock)
            rows = reader(selection)
            if self._current(request, PREVIEW) != grant:
                raise PreviewUnavailable()
            return rows
        except Exception:
            raise PreviewUnavailable() from None


@dataclass(frozen=True)
class DedicatedMemoryReadRoutes:
    """Narrow *already authenticated* transport callbacks; no general get/search,
    Mem0 token, database, client-specified owner, or storage handle.
    An actual transport/consent authority is intentionally not supplied here.
    """
    metadata: Callable
    preview: Callable | None = None
    can_preview: Callable | None = None

    def __post_init__(self):
        if not callable(self.metadata) or (self.preview is None) != (self.can_preview is None):
            raise ValueError("dedicated metadata and paired preview routes required")
        if self.preview is not None and (not callable(self.preview) or not callable(self.can_preview)):
            raise ValueError("invalid dedicated preview routes")


class WaypointMemoryBinding:
    def __init__(self, routes: DedicatedMemoryReadRoutes, request: Callable,
                 *, clock=utc_now):
        if type(routes) is not DedicatedMemoryReadRoutes or not callable(request):
            raise ValueError("verified read route and request supplier required")
        self._routes = routes
        self._request = request
        self._clock = clock

    @property
    def preview_enabled(self):
        return self._routes.preview is not None

    def metadata(self):
        try:
            request = self._request()
            if not valid_request(request, self._clock(), METADATA):
                return unavailable_metadata()
            result = self._routes.metadata(request)
            if (self._request() != request or not valid_request(request, self._clock(), METADATA)
                    or type(result) is not dict or set(result) != {"state", "schemaVersion", "items"}
                    or result["state"] != "ready" or type(result["schemaVersion"]) is not int
                    or result["schemaVersion"] != 1 or type(result["items"]) is not list
                    or not 1 <= len(result["items"]) <= MAX_SELECTED
                    or any(type(i) is not dict or set(i) != {"id"} for i in result["items"])):
                return unavailable_metadata()
            ids = [i["id"] for i in result["items"]]
            if not valid_ids(ids):
                return unavailable_metadata()
            return {"state": "ready", "schemaVersion": 1, "items": [{"id": i} for i in ids]}
        except Exception:
            return unavailable_metadata()

    def can_preview(self):
        try:
            request = self._request()
            if not self.preview_enabled or not valid_request(request, self._clock(), PREVIEW):
                return False
            return (self._routes.can_preview(request) is True
                    and self._request() == request
                    and valid_request(request, self._clock(), PREVIEW))
        except Exception:
            return False

    def preview_rows(self, ids):
        request = self._request()
        if (not self.can_preview() or self._request()!=request
                or not valid_ids(ids)):
            raise PreviewUnavailable()
        rows = self._routes.preview(request, tuple(ids))
        if self._request() != request or not self.can_preview():
            raise PreviewUnavailable()
        return rows

    def read_preview(self, ids):
        # Existing strict app-only metadata envelope discards raw/mismatched
        # responses; the model-visible result contains only status/count.
        return preview_result(ids, self.preview_rows)
