"""Detached native-widget HTTP contract. No listener, middleware, or auth issuer.

Only a separately reviewed, owner-scoped OAuth gateway may construct the
trusted context. This module cannot verify a credential or a header identity.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path

from .widget_stats import get_widget_stats

ORIGIN = "https://waypoint.403.wtf"
PATH = "/life-os/widget-stats"
AUDIENCE = ORIGIN
SCOPE = "widget.stats.read"
MAX_JSON_BYTES = 4096

_COMMON_HEADERS = (
    (b"cache-control", b"private, no-store"),
    (b"x-content-type-options", b"nosniff"),
)


@dataclass(frozen=True)
class VerifiedWidgetAuthorization:
    """Internal-only context from a verified, active, non-revoked grant.

    This type is not an authenticator. Never construct from untrusted
    headers, decoded unverified JWTs, or request payloads.
    """
    subject: str
    audience: str
    scopes: frozenset[str]
    expires_at: datetime


@dataclass(frozen=True)
class WidgetRequest:
    """Trusted HTTP adapter metadata; raw path must survive ingress unchanged."""
    server_origin: str
    method: str
    path: str
    raw_path: bytes
    query_string: bytes = b""
    body_present: bool = False
    headers: tuple[tuple[bytes, bytes], ...] = ()


@dataclass(frozen=True)
class WidgetResponse:
    status: int
    headers: tuple[tuple[bytes, bytes], ...]
    body: bytes


def _response(status: int, body: bytes = b"", extra=()) -> WidgetResponse:
    return WidgetResponse(status, _COMMON_HEADERS + tuple(extra) + (
        (b"content-length", str(len(body)).encode("ascii")),
    ), body)


def _subject(value) -> bool:
    return (isinstance(value, str) and 1 <= len(value) <= 256
            and all(char.isascii() and 33 <= ord(char) <= 126 for char in value))


def _permitted_request(request: WidgetRequest) -> bool:
    if request.body_present is not False or request.query_string != b"":
        return False
    # No credential headers are interpreted here. The external gateway owns
    # their validation before constructing the verified context.
    header_values = {}
    for name, value in request.headers:
        if not isinstance(name, bytes) or not isinstance(value, bytes):
            return False
        name = name.lower()
        if name in {b"origin", b"sec-fetch-site", b"content-length",
                    b"transfer-encoding"}:
            if name in header_values:
                return False
            header_values[name] = value
    origin = header_values.get(b"origin")
    fetch_site = header_values.get(b"sec-fetch-site")
    # Native clients omit these browser headers; same-origin is permitted.
    # Cross-site/same-site sibling origins and browser preflight are denied.
    return (
        origin in (None, ORIGIN.encode("ascii"))
        and fetch_site in (None, b"same-origin", b"none")
        and header_values.get(b"content-length") in (None, b"0")
        and b"transfer-encoding" not in header_values
    )


def widget_stats_get(
    request: WidgetRequest, *,
    authorization: VerifiedWidgetAuthorization | None = None,
    expected_owner: str | None = None,
    snapshot_path: str | Path | None = None,
    now: datetime | None = None,
) -> WidgetResponse:
    """Serve the fixed contract only after independent authorization.

    Origin/owner/path are trusted server configuration; the request never
    chooses an owner or snapshot. Default is denied, not anonymous stats.
    """
    if (request.server_origin != ORIGIN or request.path != PATH
            or request.raw_path != PATH.encode("ascii")):
        return _response(404)
    if request.method != "GET":
        return _response(405, extra=((b"allow", b"GET"),))
    if not _permitted_request(request):
        return _response(400)
    if authorization is None:
        return _response(401, extra=((b"www-authenticate", b'Bearer'),))
    if not isinstance(authorization, VerifiedWidgetAuthorization):
        return _response(403)
    current = now if now is not None else datetime.now(timezone.utc)
    expiry = authorization.expires_at
    try:
        authorized = (
            _subject(expected_owner) and _subject(authorization.subject)
            and expected_owner == authorization.subject
            and authorization.audience == AUDIENCE
            and type(authorization.scopes) is frozenset
            and authorization.scopes == frozenset({SCOPE})
            and isinstance(current, datetime) and current.utcoffset() is not None
            and isinstance(expiry, datetime) and expiry.utcoffset() is not None
            and expiry > current
        )
    except (TypeError, ValueError, OverflowError):
        authorized = False
    if not authorized:
        return _response(403)
    body = json.dumps(get_widget_stats(snapshot_path, now=current),
                      separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")
    if len(body) > MAX_JSON_BYTES:
        return _response(503)
    return _response(200, body, ((b"content-type", b"application/json"),))
