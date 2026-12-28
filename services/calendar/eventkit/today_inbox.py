"""Parked independent Calendar snapshot transport; default off.

No route, listener, provider, credential, storage, EventKit invocation or
account call. Only a reviewed existing gateway may inject verified contexts
and current explicitly owner-approved device/calendar selection. In-memory
one-use challenge + bounded current-day snapshot; not Today UI projection.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime, date, timedelta, timezone
import hashlib
import hmac
import re
import secrets
from threading import RLock
from zoneinfo import ZoneInfo

from snapshot_contract import (DeviceCalendarGrant, VerifiedNativeCalendarContext,
    CONSENT, SCOPE as UPLOAD, MAX_BYTES, validate_snapshot)

READ = "waypoint.calendar.snapshot.read"  # proposed; not registered
AUDIENCE = "waypoint-calendar-private-v1" # proposed; not registered
TTL_MS = 300_000
CHALLENGE_SECONDS = 120
OPAQUE = re.compile(r"[A-Za-z0-9_.:-]{1,128}\Z")
BINDING = re.compile(r"[0-9a-f]{32,64}\Z")
CALENDAR = re.compile(r"cal-[0-9a-f]{64}\Z")
NONCE = re.compile(r"[A-Za-z0-9_-]{43}\Z")

@dataclass(frozen=True)
class Enrollment:
    # Supplied by protected owner authorization/selection store, not wire
    # input. Revision changes on selection, grant, device or consent changes.
    grant: DeviceCalendarGrant
    revision: str
    device_ref: str
    expires_at: int
    explicit_today_export: bool = False

@dataclass(frozen=True)
class VerifiedContext:
    # Trusted gateway output, never built from user-provided owner/session or
    # model-supplied flags. Native sign-in or ordinary app read alone is not
    # a Calendar authorization.
    owner_ref: str
    session_ref: str
    binding_id: str
    revision: str
    device_ref: str | None
    audience: str
    scopes: frozenset[str]
    expires_at: int
    transport: str
    authenticated: bool = False
    request_bound: bool = False
    explicit_action: bool = False
    app_only: bool = False

@dataclass(frozen=True)
class _Pending:
    nonce_hash: bytes = field(repr=False)
    actor: tuple[str, ...] = field(repr=False)
    expires_at: int
    day: date

@dataclass(frozen=True)
class _Snapshot:
    enrollment: Enrollment = field(repr=False)
    expires_at: datetime
    observed_at: datetime
    day: str
    rows: tuple = field(repr=False)


def _match(pattern, value):
    return type(value) is str and pattern.fullmatch(value) is not None

def _now(value):
    if type(value) is not datetime or value.utcoffset() is None:
        raise ValueError("invalid trusted clock")
    return value.astimezone(timezone.utc)

def _valid_enrollment(enrollment, now):
    try:
        if type(enrollment) is not Enrollment or enrollment.explicit_today_export is not True:
            return False
        g = enrollment.grant
        return (type(g) is DeviceCalendarGrant and g.consent == CONSENT
                and _match(OPAQUE, g.owner_ref) and _match(BINDING, g.binding_id)
                and _match(OPAQUE, enrollment.revision) and _match(OPAQUE, enrollment.device_ref)
                and type(enrollment.expires_at) is int and enrollment.expires_at > now.timestamp()
                and type(g.calendar_aliases) is tuple and 1 <= len(g.calendar_aliases) <= 16
                and all(_match(CALENDAR, v) for v in g.calendar_aliases)
                and tuple(sorted(set(g.calendar_aliases))) == g.calendar_aliases
                and type(g.time_zone) is str and 0 < len(g.time_zone) <= 80 and ZoneInfo(g.time_zone) is not None)
    except (TypeError, ValueError, KeyError):
        return False

def _authorized(context, enrollment, now, *, upload):
    if type(context) is not VerifiedContext or not _valid_enrollment(enrollment, now):
        return False
    g = enrollment.grant
    if not (context.authenticated is True and context.request_bound is True and
            context.explicit_action is True and context.audience == AUDIENCE and
            context.owner_ref == g.owner_ref and _match(OPAQUE, context.session_ref) and
            context.binding_id == g.binding_id and context.revision == enrollment.revision and
            type(context.expires_at) is int and 0 < context.expires_at - now.timestamp() <= 300 and
            type(context.scopes) is frozenset and context.scopes == frozenset({UPLOAD if upload else READ})):
        return False
    if upload:
        return context.transport == "native" and context.app_only is False and context.device_ref == enrollment.device_ref
    return context.transport == "app" and context.app_only is True and context.device_ref is None

def _actor(context):
    return (context.owner_ref, context.session_ref, context.binding_id, context.revision, context.device_ref)

def _nonce_hash(nonce):
    return hashlib.sha256(nonce.encode("ascii")).digest()

def _failure(reason="unavailable"):
    return {"status": "unavailable", "reason": reason}

def _today_intersection(row, civil, zone):
    # Grant is Today only: reject an out-of-day row instead of silently
    # accepting a broader upload. Existing snapshot validator already proves
    # shape, all-day date/end and timed UTC start/end. This is a data-scope
    # check, not sorting/display or a new event provider query.
    if row["allDay"]:
        start,end=date.fromisoformat(row["start"]),date.fromisoformat(row["end"])
        return start <= civil < end
    start = datetime.fromisoformat(row["start"].replace("Z","+00:00"))
    end = datetime.fromisoformat(row["end"].replace("Z","+00:00"))
    first = start.astimezone(zone).date()
    last = (end-timedelta(microseconds=1) if end>start else end).astimezone(zone).date()
    return first <= civil <= last


class TodayInbox:
    """One owner, one bound device, one pending upload, one memory-only result.

    Provider/owner lookup is a narrowly reviewed local authorization callback,
    NOT an account/network read. No automatic refresh or background dispatch.
    Default disabled. Process lifetime is deliberately non-durable.
    """
    def __init__(self, *, enabled=False, enrollment_lookup=None,
                 clock=lambda: datetime.now(timezone.utc)):
        if type(enabled) is not bool or (enabled and not callable(enrollment_lookup)) or not callable(clock):
            raise ValueError("invalid Calendar inbox composition")
        self._enabled = enabled
        self._lookup = enrollment_lookup
        self._clock = clock
        self._lock = RLock()
        self._current = None
        self._pending = None
        self._snapshot = None
        self._expired = False

    def clear(self):
        """Trusted local lifecycle hook (logout/revocation), no public route."""
        with self._lock:
            self._current = self._pending = self._snapshot = None
            self._expired = False

    def expire(self):
        """Trusted local supervisor timer hook; only expire memory, never query provider."""
        with self._lock:
            try:self._enrollment(_now(self._clock()))
            except Exception:self.clear()

    def _enrollment(self, now):
        if not self._enabled:
            return None
        try:
            enrollment = self._lookup()
        except Exception:
            enrollment = None
        if not _valid_enrollment(enrollment, now):
            self.clear()
            return None
        if self._current != enrollment:
            self._pending = self._snapshot = None
            self._expired = False
            self._current = enrollment
        if self._pending is not None and self._pending.expires_at <= now.timestamp():
            self._pending = None
        snap=self._snapshot
        if snap is not None and (now>=snap.expires_at or now.astimezone(ZoneInfo(enrollment.grant.time_zone)).date().isoformat()!=snap.day):
            self._snapshot=None
            self._expired=True
        return enrollment

    def challenge(self, *, context):
        """One-shot challenge to an explicitly authorized native Today read."""
        with self._lock:
            try:
                now = _now(self._clock())
                enrollment = self._enrollment(now)
                if not _authorized(context,enrollment,now,upload=True):
                    return _failure("not-authorized")
                if self._pending is not None:
                    return _failure("upload-pending")
                nonce=secrets.token_urlsafe(32)
                if not _match(NONCE,nonce):
                    return _failure()
                expiry=min(int(now.timestamp())+CHALLENGE_SECONDS,context.expires_at,enrollment.expires_at)
                day=now.astimezone(ZoneInfo(enrollment.grant.time_zone)).date()
                self._pending=_Pending(_nonce_hash(nonce),_actor(context),expiry,day)
                return {"status":"ready","challenge":nonce,"expiresAt":expiry,
                        "day":day.isoformat(),"timeZone":enrollment.grant.time_zone}
            except Exception:
                return _failure()

    def upload(self, *, context, challenge, raw):
        """Consume exact challenge before validation. No real upload here."""
        with self._lock:
            try:
                now=_now(self._clock());enrollment=self._enrollment(now)
                if not _authorized(context,enrollment,now,upload=True):
                    return _failure("not-authorized")
                pending=self._pending
                if (pending is None or pending.actor!=_actor(context) or
                    not _match(NONCE,challenge) or not hmac.compare_digest(pending.nonce_hash,_nonce_hash(challenge))):
                    return _failure("challenge-required")
                # Only the exact authorized actor and nonce consume this
                # challenge; invalid payload cannot retry with the same nonce.
                self._pending=None
                g=enrollment.grant;zone=ZoneInfo(g.time_zone)
                if pending.day!=now.astimezone(zone).date() or type(raw) is not bytes or not 0<len(raw)<=MAX_BYTES:
                    return _failure("snapshot-unavailable")
                checked=validate_snapshot(raw,g,VerifiedNativeCalendarContext(g.owner_ref,frozenset({UPLOAD}),True),now)
                if checked.get("status")!="validated-device-snapshot" or checked.get("day")!=pending.day.isoformat():
                    return _failure("snapshot-unavailable")
                if not all(_today_intersection(r,pending.day,zone) for r in checked["events"]):
                    return _failure("snapshot-outside-today")
                observed=datetime.fromisoformat(checked["observedAt"].replace("Z","+00:00"))
                finished=_now(self._clock())
                if self._enrollment(finished)!=enrollment or not _authorized(context,enrollment,finished,upload=True):
                    return _failure("not-authorized")
                until=min(observed+timedelta(milliseconds=TTL_MS),
                          now+timedelta(milliseconds=TTL_MS),
                          datetime.fromtimestamp(enrollment.expires_at,timezone.utc))
                if finished>=until or finished.astimezone(zone).date()!=pending.day:
                    return _failure("snapshot-unavailable")
                # Discard calendar alias; no device/session/owner/scope IDs in
                # returned snapshot. eventAlias is already opaque per binding.
                rows=tuple({"key":r["eventAlias"],"title":r["title"],"allDay":r["allDay"],
                            "start":r["start"],"end":r["end"]} for r in checked["events"])
                self._snapshot=_Snapshot(enrollment,until,observed,pending.day.isoformat(),rows)
                self._expired=False
                # No titles, dates, row IDs or provider values in upload ack.
                return {"status":"accepted","coverage":"selected-device-query-only","storedInMemory":True}
            except Exception:
                return _failure("snapshot-unavailable")

    def read(self, *, context):
        """Private app-only observation, no incoming provider/native reads."""
        with self._lock:
            try:
                now=_now(self._clock());enrollment=self._enrollment(now)
                if not _authorized(context,enrollment,now,upload=False):
                    return _failure("not-authorized")
                snap=self._snapshot
                if snap is None or snap.enrollment!=enrollment:
                    if self._expired:
                        return {"status":"stale","source":"eventkit-device-calendar-v1","coverage":"selected-device-query-only"}
                    return _failure("device-snapshot-missing")
                ttl=int((snap.expires_at-now).total_seconds()*1000)
                if ttl<=0:
                    self._snapshot=None;self._expired=True
                    return {"status":"stale","source":"eventkit-device-calendar-v1","coverage":"selected-device-query-only"}
                # Private trusted composition gets bounded event observation;
                # existing Today projection handles ordering/display. Never
                # label it complete iCloud data or expose model-visible rows.
                return {"status":"ready","schemaVersion":1,"source":"eventkit-device-calendar-v1",
                        "coverage":"selected-device-query-only","day":snap.day,
                        "timeZone":enrollment.grant.time_zone,
                        "observedAt":snap.observed_at.isoformat().replace("+00:00","Z"),
                        "expiresInMs":min(TTL_MS,ttl),"events":[dict(row) for row in snap.rows]}
            except Exception:
                return _failure()
