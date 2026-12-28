"""Parked pure current-owner civil-day habit check-in guard.

No route, grant, context source, provider, data access or actual writer. The
future host must supply independently verified current and one-use confirmed
request/occurrence identities from trusted authorities, not caller assertions.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date, datetime, timezone
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

KEY = re.compile(r'[A-Za-z0-9_.:-]{1,128}\Z')
NAMESPACE = re.compile(r'[0-9a-f]{32,64}\Z')
LIST_ALIAS = re.compile(r'list-[0-9a-f]{64}\Z')
ZONE = re.compile(r'[A-Za-z][A-Za-z0-9_+-]*(?:/[A-Za-z0-9_+-]+)*\Z')
SCOPES = frozenset(('waypoint.mcp.read', 'waypoint.progress.write'))
ROLES = frozenset(('legacy', 'good', 'bad'))
# This proposed confirmation bound mirrors the existing native 60s gate;
# it is not an authorization policy or a new capability.
MAX_CONFIRMATION_MS = 60_000
MAX_VERSION = (1 << 53) - 2


@dataclass(frozen=True)
class CheckInRequest:
    habit_id: str
    day: str
    done: bool
    expected_version: int


@dataclass(frozen=True)
class SelectedOccurrenceBinding:
    # Exact identities supplied by an independent owner/selection and
    # occurrence authority, not names, a local row key or request data.
    store_ref: str
    source_ref: str
    alias_namespace: str
    selected_list_alias: str
    occurrence_ref: str
    role: str


@dataclass(frozen=True)
class TrustedClockSample:
    # Nonrenewable process/boot clock epoch. A future server must provide
    # a trusted suspend-accounting monotonic clock and wall-clock high watermark.
    epoch_ref: str
    wall_ms: int
    monotonic_ms: int


@dataclass(frozen=True)
class CurrentOwnerWriteContext:
    # Actual existing authenticated, request-bound, explicit owner write
    # context supplied by a future verified gateway; no caller JSON mapping.
    owner_ref: str
    actor_ref: str
    session_ref: str
    request_ref: str
    mapping_revision: str
    home_zone: str
    scopes: frozenset[str]
    binding: SelectedOccurrenceBinding
    last_clock: TrustedClockSample
    expires_at_wall_ms: int


@dataclass(frozen=True)
class ConfirmedCheckIn:
    # The exact one-use action record supplied by trusted, visible owner
    # confirmation; construction here does not establish actual confirmation.
    owner_ref: str
    actor_ref: str
    session_ref: str
    request_ref: str
    mapping_revision: str
    home_zone: str
    binding: SelectedOccurrenceBinding
    request: CheckInRequest
    issued_clock: TrustedClockSample
    expires_at_wall_ms: int


@dataclass(frozen=True)
class CurrentScheduledOccurrence:
    # Independently verified existing scheduled occurrence from the approved
    # store and current role mapping, NOT a provider current-record snapshot.
    owner_ref: str
    mapping_revision: str
    binding: SelectedOccurrenceBinding
    habit_id: str
    day: str
    home_zone: str
    current_version: int
    current_done: bool


def _key(value) -> bool:
    return type(value) is str and KEY.fullmatch(value) is not None


def _day(value) -> bool:
    if type(value) is not str or re.fullmatch(r'\d{4}-\d{2}-\d{2}', value) is None:
        return False
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def _zone(value) -> ZoneInfo | None:
    if (type(value) is not str or not 0 < len(value) <= 80 or ZONE.fullmatch(value) is None or
            value in {'localtime', 'Factory'} or value.startswith(('right/', 'posix/'))):
        return None
    try:
        return ZoneInfo(value)
    except (ValueError, ZoneInfoNotFoundError):
        return None


def _version(value) -> bool:
    return type(value) is int and 0 <= value <= MAX_VERSION


def _request(value) -> bool:
    return (type(value) is CheckInRequest and _key(value.habit_id) and _day(value.day) and
            type(value.done) is bool and _version(value.expected_version))


def _binding(value) -> bool:
    return (type(value) is SelectedOccurrenceBinding and
            all(_key(v) for v in (value.store_ref, value.source_ref, value.occurrence_ref)) and
            type(value.alias_namespace) is str and NAMESPACE.fullmatch(value.alias_namespace) is not None and
            type(value.selected_list_alias) is str and LIST_ALIAS.fullmatch(value.selected_list_alias) is not None and
            type(value.role) is str and value.role in ROLES)


def _clock(value) -> bool:
    return (type(value) is TrustedClockSample and _key(value.epoch_ref) and
            type(value.wall_ms) is int and 0 <= value.wall_ms < (1 << 53) and
            type(value.monotonic_ms) is int and 0 <= value.monotonic_ms < (1 << 53))


def current_checkin_allowed(request: CheckInRequest, context: CurrentOwnerWriteContext | None,
                            confirmation: ConfirmedCheckIn | None, occurrence: CurrentScheduledOccurrence | None,
                            *, clock: TrustedClockSample) -> bool:
    """Fail closed; only exact, state-changing, current civil-day check-in.

    True means these already independently trusted detached inputs agree, not
    that authorization or consent was established. The host must still verify
    current owner/actor/session/scope/role/source/store/list/occurrence and consume
    the request-bound confirmation atomically with CAS, the nonrenewable clock
    epoch, and fresh trusted wall and suspend-accounting monotonic clocks
    immediately before mutation. Recheck/advance the private per-request clock
    watermark atomically; rollback, restart or lost watermark denies instead
    of renewing. This helper has no side effects, retry or replay authority.
    """
    if (not _request(request) or type(context) is not CurrentOwnerWriteContext or
            type(confirmation) is not ConfirmedCheckIn or type(occurrence) is not CurrentScheduledOccurrence or
            not _clock(clock)):
        return False
    if (not all(_key(v) for v in (context.owner_ref, context.actor_ref, context.session_ref,
                                  context.request_ref, context.mapping_revision, confirmation.owner_ref,
                                  confirmation.actor_ref, confirmation.session_ref, confirmation.request_ref,
                                  confirmation.mapping_revision, occurrence.owner_ref, occurrence.mapping_revision,
                                  occurrence.habit_id)) or
            type(context.scopes) is not frozenset or any(type(scope) is not str for scope in context.scopes) or
            context.scopes != SCOPES or
            any(type(zone) is not str for zone in (context.home_zone, confirmation.home_zone, occurrence.home_zone)) or
            not all(_binding(binding) for binding in (context.binding, confirmation.binding, occurrence.binding)) or
            context.binding != confirmation.binding or context.binding != occurrence.binding or
            not _clock(context.last_clock) or not _clock(confirmation.issued_clock) or
            type(context.expires_at_wall_ms) is not int or not clock.wall_ms < context.expires_at_wall_ms < (1 << 53) or
            type(confirmation.expires_at_wall_ms) is not int):
        return False
    issued, last = confirmation.issued_clock, context.last_clock
    if (issued.epoch_ref != last.epoch_ref or issued.epoch_ref != clock.epoch_ref or
            not issued.wall_ms <= last.wall_ms <= clock.wall_ms < confirmation.expires_at_wall_ms <= context.expires_at_wall_ms or
            not issued.monotonic_ms <= last.monotonic_ms <= clock.monotonic_ms or
            confirmation.expires_at_wall_ms - issued.wall_ms > MAX_CONFIRMATION_MS or
            clock.monotonic_ms - issued.monotonic_ms >= confirmation.expires_at_wall_ms - issued.wall_ms):
        return False
    if ((confirmation.owner_ref, confirmation.actor_ref, confirmation.session_ref, confirmation.request_ref,
         confirmation.mapping_revision, confirmation.home_zone) !=
            (context.owner_ref, context.actor_ref, context.session_ref, context.request_ref,
             context.mapping_revision, context.home_zone) or
            (occurrence.owner_ref, occurrence.mapping_revision, occurrence.home_zone) !=
            (context.owner_ref, context.mapping_revision, context.home_zone) or
            not _request(confirmation.request) or confirmation.request != request or
            not _day(occurrence.day) or not _version(occurrence.current_version) or
            type(occurrence.current_done) is not bool or occurrence.current_done == request.done or
            (occurrence.habit_id, occurrence.day, occurrence.current_version) !=
            (request.habit_id, request.day, request.expected_version)):
        return False
    zone = _zone(context.home_zone)
    if zone is None:
        return False
    try:
        current_day = datetime.fromtimestamp(clock.wall_ms // 1000, timezone.utc).astimezone(zone).date().isoformat()
        issued_day = datetime.fromtimestamp(issued.wall_ms // 1000, timezone.utc).astimezone(zone).date().isoformat()
    except (ValueError, OverflowError, OSError):
        return False
    # Home day is a civil calendar date (including DST), never sleep-onset,
    # a client day, UTC by fallback, or an assumed 24h duration.
    return request.day == current_day == issued_day
