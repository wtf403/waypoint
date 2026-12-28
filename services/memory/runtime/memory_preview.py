"""Optional selected Mem0 previews; no live activation or credentials.

Run SelectedPreviewProvider only on the trusted Mem0 side. The Waypoint tool
accepts a separately scoped read-only preview callable, never Mem0's general
owner token, storage, list, or raw get API. Registration is an explicit future
integration step; neither a client-supplied owner nor UI state grants access.
"""
from dataclasses import dataclass
from datetime import date, datetime, timezone
import re
from typing import Annotated, Callable, Literal
import unicodedata

from mcp.types import CallToolResult, ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field

UUID = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
OPAQUE = re.compile(r"[-A-Za-z0-9_.:]{1,128}")
SCOPE = "memory.preview_selected"
MAX_SELECTED = 5
MAX_EXCERPT = 180
MAX_MEMORY_BYTES = 2048
MAX_GRANT_SECONDS = 300


@dataclass(frozen=True)
class PreviewGrant:
    # A verified, current, server-side authorization/metadata selection only.
    # The future authenticator must bind these to the *same* authenticated
    # Waypoint account, Mem0 owner, and consented read-only audience.
    account: str
    mem0_owner: str
    consent_id: str
    scope: str
    selected_ids: tuple[str, ...]
    issued_at: int
    expires_at: int


def valid_ids(ids):
    return (
        type(ids) in (list, tuple)
        and 1 <= len(ids) <= MAX_SELECTED
        and all(type(i) is str and UUID.fullmatch(i) for i in ids)
        and len(set(ids)) == len(ids)
    )


def valid_grant(grant, now):
    return (
        type(grant) is PreviewGrant
        and all(type(i) is str and OPAQUE.fullmatch(i)
                for i in (grant.account, grant.mem0_owner, grant.consent_id))
        and grant.scope == SCOPE
        and type(grant.selected_ids) is tuple
        and valid_ids(grant.selected_ids)
        and type(grant.issued_at) is int and type(grant.expires_at) is int
        and 0 < grant.expires_at - grant.issued_at <= MAX_GRANT_SECONDS
        and grant.issued_at <= now < grant.expires_at
    )


def utc_now():
    return int(datetime.now(timezone.utc).timestamp())


class PreviewUnavailable(Exception):
    """Generic denial; no record identity, provider error, or content."""


def excerpt(record, expected_id, owner, now):
    # Mem0 OSS get(id) is intentionally a point read, *not* an owner filter.
    # Verify the returned identity and exact stored user_id within the trusted
    # Mem0 process before any content crosses the service boundary.
    if (type(record) is not dict or record.get("id") != expected_id
            or record.get("user_id") != owner):
        raise PreviewUnavailable()
    expiration = record.get("expiration_date")
    if expiration is not None:
        if type(expiration) is not str or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", expiration):
            raise PreviewUnavailable()
        if date.fromisoformat(expiration) < datetime.fromtimestamp(now, timezone.utc).date():
            raise PreviewUnavailable()
    value = record.get("memory")
    if type(value) is not str or not 1 <= len(value.encode("utf-8", errors="strict")) <= MAX_MEMORY_BYTES:
        raise PreviewUnavailable()
    # Allow ordinary text/newlines, not hidden directional/format controls.
    # Do not infer, rewrite, use markdown, resolve links, or generate content.
    if any(unicodedata.category(c).startswith("C") and c not in "\n\r\t" for c in value):
        raise PreviewUnavailable()
    text = " ".join(value.split())
    if not text:
        raise PreviewUnavailable()
    if len(text) > MAX_EXCERPT:
        text = text[: MAX_EXCERPT - 1] + "…"
    return {"id": expected_id, "text": text}


class SelectedPreviewProvider:
    """Mem0-side read-only operation, called only after trusted authorization.

    resolve_current is a server-side callback for the same authenticated
    account/session. A missing/revoked/stale grant is indistinguishable from
    unavailable. get_one is the local pinned Mem0 Memory.get, nothing else.
    No grants or snapshots are fetched/created by this class.
    """
    def __init__(self, authenticated_account: Callable[[], str | None],
                 resolve_current: Callable[[], PreviewGrant | None],
                 get_one: Callable[[str], dict | None], *, clock=utc_now):
        self.authenticated_account = authenticated_account
        self.resolve_current = resolve_current
        self.get_one = get_one
        self.clock = clock

    def __call__(self, ids):
        # Validate the entire request before any point read. Never choose IDs.
        if not valid_ids(ids):
            raise PreviewUnavailable()
        selection = tuple(ids)
        try:
            grant = self.resolve_current()
            if (not valid_grant(grant, self.clock())
                    or self.authenticated_account() != grant.account
                    or not set(selection) <= set(grant.selected_ids)):
                raise PreviewUnavailable()
            rows = []
            for memid in selection:
                # Read a currently authorized selected ID only; discard the
                # entire response if the authorization changes at any point.
                if (self.authenticated_account() != grant.account or self.resolve_current() != grant
                        or not valid_grant(grant, self.clock())):
                    raise PreviewUnavailable()
                record = self.get_one(memid)
                rows.append(excerpt(record, memid, grant.mem0_owner, self.clock()))
                del record
            if (self.authenticated_account() != grant.account or self.resolve_current() != grant
                        or not valid_grant(grant, self.clock())):
                raise PreviewUnavailable()
            return rows
        except Exception:
            raise PreviewUnavailable() from None


class PreviewStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["ready", "unavailable"]
    count: Annotated[int, Field(ge=0, le=MAX_SELECTED)]


def unavailable():
    return CallToolResult(content=[], structuredContent={"status": "unavailable", "count": 0})


def preview_result(ids, read_selected):
    """Waypoint-side envelope; only short preview rows in UI-only metadata.

    The supplied callable must be the independently consented, owner-bound
    *preview-specific* read route, not general Mem0 get/search or arbitrary RPC.
    An absent/disabled callable cannot produce content.
    """
    if read_selected is None or not valid_ids(ids):
        return unavailable()
    try:
        rows = read_selected(tuple(ids))
        if (type(rows) is not list or len(rows) != len(ids)
                or any(type(row) is not dict or set(row) != {"id", "text"}
                       or row["id"] != mid or type(row["text"]) is not str
                       or not 1 <= len(row["text"]) <= MAX_EXCERPT
                       or any(unicodedata.category(c).startswith("C") for c in row["text"])
                       for row, mid in zip(rows, ids))):
            return unavailable()
        return CallToolResult(
            content=[], structuredContent={"status": "ready", "count": len(rows)},
            _meta={"memoryPreviews": rows},
        )
    except Exception:
        return unavailable()


def register_selected_preview(server, read_selected=None, *, security_schemes=None):
    """Default off; no advertised capability without reviewed scoped reader.

    Must be called only after actual authenticated binding and supported private
    host UI metadata delivery are proven. This source candidate has no caller.
    """
    if read_selected is None:
        return False

    meta={"ui": {"visibility": ["app"]}}
    if security_schemes is not None:
        meta["securitySchemes"]=security_schemes

    @server.tool(
        name="memory.preview_selected", title="Preview selected memories",
        description="Read up to five currently authorized selected memory excerpts in the app only.",
        annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False,
                                    idempotentHint=True, openWorldHint=False),
        meta=meta,
    )
    def selected(ids: Annotated[list[str], Field(min_length=1, max_length=MAX_SELECTED)]) -> Annotated[CallToolResult, PreviewStatus]:
        return preview_result(ids, read_selected)

    return True
