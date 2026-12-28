"""Parked pure habit role partition; not an authority or provider adapter.

Inputs must come from an independently verified, current server-side owner
choice and selected-list authorization. Nothing here loads them, grants a
scope, fetches records, scores completion, opens a route, or enables writes.
"""
from __future__ import annotations
from dataclasses import dataclass
import re
from typing import Literal

Role = Literal['legacy', 'good', 'bad']
Assignment = tuple[Role, str]
ALIAS = re.compile(r'list-[0-9a-f]{64}\Z')
NAMESPACE = re.compile(r'[0-9a-f]{32,64}\Z')
OPAQUE = re.compile(r'[A-Za-z0-9_.:-]{1,128}\Z')  # existing legacy owner/mapping keys
# Max's explicit product rule. A verified checked Bad entry records that
# the behavior happened; never infer avoidance from unchecked/absent data
# or add it to the positive Good numerator. No scoring/occurrence proof here.
BAD_CHECKED_MEANING = 'happened'


@dataclass(frozen=True)
class OwnerHabitRoleChoice:
    # Detached owner choice, NOT a request body or a verified grant by itself.
    owner_ref: str
    binding_id: str
    mapping_revision: str
    selected_scope: tuple[str, ...]
    expires_at: int
    assignments: tuple[Assignment, ...]


@dataclass(frozen=True)
class CurrentHabitSelection:
    # Independently verified current owner, namespace, choice revision and
    # exact allowed provider aliases. The new module never supplies these.
    owner_ref: str
    binding_id: str
    mapping_revision: str
    selected_scope: tuple[str, ...]
    expires_at: int


@dataclass(frozen=True)
class CurrentCalendarSelection:
    # Already independently authorized Calendar/Today Reminders subset; the
    # alias namespace and current habit mapping revision must be the same.
    owner_ref: str
    binding_id: str
    mapping_revision: str
    selected_scope: tuple[str, ...]
    expires_at: int


def _valid_scope(scope) -> bool:
    return (type(scope) is tuple and 0 < len(scope) <= 64 and
            all(type(key) is str and ALIAS.fullmatch(key) for key in scope) and
            len(set(scope)) == len(scope))


def _current(selection, now) -> bool:
    return (type(now) is int and now >= 0 and
            type(selection.owner_ref) is str and OPAQUE.fullmatch(selection.owner_ref) is not None and
            type(selection.binding_id) is str and NAMESPACE.fullmatch(selection.binding_id) is not None and
            type(selection.mapping_revision) is str and OPAQUE.fullmatch(selection.mapping_revision) is not None and
            type(selection.expires_at) is int and selection.expires_at > now and
            _valid_scope(selection.selected_scope))


def read_roles(choice: OwnerHabitRoleChoice | None, current: CurrentHabitSelection | None,
               *, now: int) -> tuple[Assignment, ...] | None:
    """Classify only explicitly designated already-authorized lists, or deny.

    Old singular choice is 'legacy', never implicitly Good. Dual mode
    requires both separately designated Good and Bad aliases, disjoint and
    in the exact selected scope. Unknown/expired/mixed inputs return None.
    Returns role labels and opaque list references for an internal consumer
    only; a future app-only response may not expose the private aliases.
    """
    if (type(choice) is not OwnerHabitRoleChoice or type(current) is not CurrentHabitSelection or
            not _current(choice, now) or not _current(current, now) or
            (choice.owner_ref, choice.binding_id, choice.mapping_revision, choice.selected_scope) !=
            (current.owner_ref, current.binding_id, current.mapping_revision, current.selected_scope)):
        return None
    assignments = choice.assignments
    if (type(assignments) is not tuple or len(assignments) not in (1, 2) or
            any(type(pair) is not tuple or len(pair) != 2 or type(pair[0]) is not str or
                type(pair[1]) is not str or pair[1] not in current.selected_scope for pair in assignments)):
        return None
    if tuple(role for role, _ in assignments) not in (('legacy',), ('good', 'bad')):
        return None
    if len({key for _, key in assignments}) != len(assignments):
        return None
    return tuple((role, key) for role, key in assignments)


def calendar_exclusions(choice: OwnerHabitRoleChoice | None, current: CurrentHabitSelection | None,
                        calendar: CurrentCalendarSelection | None, *, now: int) -> frozenset[str] | None:
    """Exact roles intersected with an already verified Calendar selection.

    None means designation/authority unverified, not an empty exclusion set.
    Valid empty intersection means none of the separately selected Calendar
    lists are the known habits lists. No discovery or provider call occurs.
    Legacy single-alias behaviour is retained without silently reassigning it.
    """
    roles = read_roles(choice, current, now=now)
    if (roles is None or type(calendar) is not CurrentCalendarSelection or not _current(calendar, now) or
            (calendar.owner_ref, calendar.binding_id, calendar.mapping_revision) !=
            (current.owner_ref, current.binding_id, current.mapping_revision)):
        return None
    return frozenset(key for _, key in roles if key in calendar.selected_scope)
