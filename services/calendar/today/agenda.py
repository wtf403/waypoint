"""Default-off, source-only Today projection of already authorized snapshots.

No provider call, network, filesystem, credential, new tool, route, session or
storage. The private composition, not caller/tool JSON, supplies the verified
scope identities and existing observations. Do not mount this by default.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
import json
from math import ceil
import re
from zoneinfo import ZoneInfo

from calendar_binding import CalendarGrant, grant_valid
from reminders_binding import OpenItems, FRESH_MS, alias, scope_valid
from current_records_binding import CurrentItems

CALENDAR_FRESH_MS = 300_000  # Existing Calendar client snapshot bound.
MAX_VISIBLE = 30
MAX_GRAPH_NODES = 120
MAX_GRAPH_LISTS = 30
MAX_SAFE_INTEGER = (1 << 53) - 1
BINDING = re.compile(r"[0-9a-f]{32,64}\Z")
DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")
INSTANT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})\Z")
EVENT_KEYS = {"id", "kind", "recurrenceId", "key", "title", "allDay", "start", "end", "startHome", "endHome"}
V1_NODE_KEYS = {"key", "parentKey", "title", "dueDate", "group", "done"}
V2_NODE_KEYS = {"key", "parentKey", "title", "dueDate", "dueSource", "recordGroup", "recordCompleted",
                "recordCompletedAt", "completionSource", "recurrence"}
V2_ROW_KEYS = (V2_NODE_KEYS - {"parentKey"}) | {"listKey", "listTitle"}


@dataclass(frozen=True)
class VerifiedCalendarObservation:
    # Construct only after the reviewed selected Calendar reader returned;
    # observed_at is the trusted start of that read, never a client timestamp.
    grant: CalendarGrant
    observed_at: datetime
    snapshot: dict


@dataclass(frozen=True)
class ReminderSelection:
    # binding_id denotes the independently authorized alias namespace. Both
    # selected scope and designated Habits alias MUST originate in the same
    # verified namespace, including when Habits is outside selected_scope.
    # The trusted owner-selection store, not guessed list titles, supplies it.
    binding_id: str
    selected_scope: tuple[str, ...]
    habits_list_key: str | None


@dataclass(frozen=True)
class VerifiedReminderObservation:
    # This is server-internal, never decoded from a tool request/body.
    binding_id: str
    observed: OpenItems | CurrentItems


def _need(ok):
    if not ok:
        raise ValueError("Today snapshot unverifiable")


def _text(value, limit=256):
    return (type(value) is str and 0 < len(value) <= limit and
            not any(ord(char) < 32 or ord(char) == 127 for char in value))


def _exact(value, keys):
    return type(value) is dict and set(value) == set(keys)


def _day(value):
    _need(type(value) is str and DAY.fullmatch(value))
    result = date.fromisoformat(value)
    _need(result.isoformat() == value)
    return result


def _instant(value):
    _need(type(value) is str and INSTANT.fullmatch(value) and not value.endswith("-00:00"))
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    _need(result.utcoffset() is not None)
    return result


def _utc(value):
    _need(isinstance(value, datetime) and value.utcoffset() is not None)
    return value.astimezone(timezone.utc)


def _stamp(value):
    return _utc(value).isoformat().replace("+00:00", "Z")


def _civil_day_remaining_ms(now, zone):
    # Expire Today against the selected home's next *civil* date, not an
    # assumed 24-hour elapsed day, browser zone, bedtime or wake-up time.
    # A repeated midnight uses the earliest verified instant. If midnight
    # has no exact representation, withhold the Today projection rather
    # than invent a boundary. Floor so the lease cannot round past it.
    current = _utc(now)
    next_day = current.astimezone(zone).date() + timedelta(days=1)
    naive = datetime.combine(next_day, time.min)
    candidates = {naive.replace(tzinfo=zone, fold=fold).astimezone(timezone.utc)
                  for fold in (0, 1)}
    valid = {x for x in candidates
             if x.astimezone(zone).replace(tzinfo=None) == naive}
    if not valid:
        return 0
    return max(0, (min(valid) - current) // timedelta(milliseconds=1))


def _ttl(observed, now, zone, budget):
    elapsed = _utc(now) - _utc(observed)
    _need(elapsed >= timedelta(0))
    if observed.astimezone(zone).date() != now.astimezone(zone).date():
        return 0
    return max(0, min(budget - ceil(elapsed.total_seconds() * 1000),
                      _civil_day_remaining_ms(now, zone)))


def _unavailable(reason):
    # No provider response, credential, scope ID or exception details.
    return {"status": "unavailable", "reason": reason}


def _ready(observed, ttl, coverage, items, truncated):
    return {"status": "ready", "observedAt": _stamp(observed),
            "expiresInMs": ttl, "coverage": coverage,
            "items": items, "truncated": truncated}


def _events(grant, observation, zone_name, zone, now, today):
    if not grant_valid(grant):
        return _unavailable("not-authorized")
    if type(observation) is not VerifiedCalendarObservation:
        return _unavailable("snapshot-unavailable")
    try:
        _need(observation.grant == grant and grant.time_zone == zone_name)
        ttl = _ttl(observation.observed_at, now, zone, CALENDAR_FRESH_MS)
        if not ttl:
            return {"status": "stale"}
        envelope = observation.snapshot
        _need(_exact(envelope, {"status", "schemaVersion", "view", "day", "timeZone", "data"}) and
              envelope["status"] == "ready" and type(envelope["schemaVersion"]) is int and envelope["schemaVersion"] == 1
              and envelope["view"] == "calendar" and envelope["day"] == today.isoformat()
              and envelope["timeZone"] == zone_name)
        data = envelope["data"]
        _need(_exact(data, {"items", "truncated"}) and type(data["items"]) is list and
              len(data["items"]) <= MAX_VISIBLE and type(data["truncated"]) is bool)
        seen, result = set(), []
        for item in data["items"]:
            _need(_exact(item, EVENT_KEYS) and item["kind"] == "event" and
                  type(item["id"]) is int and 1 <= item["id"] <= MAX_SAFE_INTEGER and
                  (item["recurrenceId"] is None or type(item["recurrenceId"]) is str and re.fullmatch(r"[0-9a-f]{64}", item["recurrenceId"])) and
                  _text(item["key"], 512) and item["key"] == json.dumps(["event", item["id"], item["recurrenceId"]], separators=(",", ":")) and
                  item["key"] not in seen and _text(item["title"]) and type(item["allDay"]) is bool)
            seen.add(item["key"])
            if item["allDay"]:
                start, end = _day(item["start"]), _day(item["end"])
                _need(start < end and item["startHome"] == item["start"] and item["endHome"] == item["end"])
                first_day, last_day = start, end - timedelta(days=1)
                order = (0, first_day.isoformat(), item["key"])
            else:
                _need(type(item["start"]) is str and item["start"].endswith("Z") and
                      type(item["end"]) is str and item["end"].endswith("Z"))
                start, end = _utc(_instant(item["start"])), _utc(_instant(item["end"]))
                home_start, home_end = _instant(item["startHome"]), _instant(item["endHome"])
                _need(start <= end and _utc(home_start) == start and _utc(home_end) == end and
                      home_start.replace(tzinfo=None) == start.astimezone(zone).replace(tzinfo=None) and
                      home_end.replace(tzinfo=None) == end.astimezone(zone).replace(tzinfo=None) and
                      home_start.utcoffset() == start.astimezone(zone).utcoffset() and
                      home_end.utcoffset() == end.astimezone(zone).utcoffset())
                first_day = start.astimezone(zone).date()
                last_day = (end - timedelta(microseconds=1) if end > start else end).astimezone(zone).date()
                order = (1, start, item["key"])
            # Validate exact original seven-day bounded snapshot; no other
            # dates may be introduced by caller/UI or provider scope expansion.
            _need(first_day <= last_day and last_day >= today and first_day <= today + timedelta(days=6))
            if first_day <= today <= last_day:
                result.append((order, {"key": item["key"], "title": item["title"],
                    "allDay": item["allDay"], "start": item["start"], "end": item["end"],
                    "firstDay": first_day.isoformat(), "lastDay": last_day.isoformat()}))
        result.sort(key=lambda entry: entry[0])
        return _ready(observation.observed_at, ttl, "selected-calendar-window",
                      [row for _, row in result[:MAX_VISIBLE]], data["truncated"] or len(result) > MAX_VISIBLE)
    except (TypeError, ValueError, OverflowError, KeyError):
        return _unavailable("snapshot-unavailable")


def _binding(value):
    return type(value) is str and BINDING.fullmatch(value) is not None


def _node(node, *, v2, today, seen):
    keys = V2_NODE_KEYS if v2 else V1_NODE_KEYS
    _need(_exact(node, keys) and alias(node["key"], "task") and node["key"] not in seen and
          _text(node["title"]) and (node["parentKey"] is None or alias(node["parentKey"], "task")))
    seen.add(node["key"])
    due = _day(node["dueDate"]) if node["dueDate"] is not None else None
    group = "undated" if due is None else ("overdue" if due < today else ("today" if due == today else "upcoming"))
    if v2:
        _need(node["recordGroup"] == group and type(node["recordCompleted"]) is bool and
              node["dueSource"] == ("unavailable" if due is None else "provider-record") and
              node["completionSource"] == "provider-record-only" and
              (node["recordCompletedAt"] is None or (node["recordCompleted"] and _instant(node["recordCompletedAt"]))))
        # Never evaluate recurrence rules or use completion time as a due date.
        repeat = node["recurrence"]
        _need(repeat is None or (_exact(repeat, {"kind", "frequency", "interval"}) and
              repeat["kind"] == "linked-rule" and repeat["frequency"] in {"daily", "weekly", "monthly", "yearly", "hourly"}
              and type(repeat["interval"]) is int and 1 <= repeat["interval"] <= 10000))
        done = node["recordCompleted"]
    else:
        _need(node["group"] == group and type(node["done"]) is bool)
        done = node["done"]
    return due, done


def _reminder_row(node, list_title, today):
    return {"key": node["key"], "title": node["title"], "listTitle": list_title, "dueDate": today.isoformat()}


def _tree_today(observed, selected, today):
    v2 = type(observed) is CurrentItems
    tree = observed.tree
    if v2:
        _need(_exact(tree, {"schemaVersion", "kind", "observation", "coverage", "occurrenceCoverage", "lists"})
              and type(tree["schemaVersion"]) is int and tree["schemaVersion"] == 2
              and tree["kind"] == "verified-selected-list-current-record-graph"
              and tree["observation"] == "current-provider-records" and tree["coverage"] == "unknown"
              and tree["occurrenceCoverage"] == "unknown")
    else:
        _need(_exact(tree, {"schemaVersion", "kind", "lists"})
              and type(tree["schemaVersion"]) is int and tree["schemaVersion"] == 1
              and tree["kind"] == "verified-selected-list-graph")
    lists = tree["lists"]
    _need(type(lists) is list and len(lists) == len(selected.selected_scope) <= MAX_GRAPH_LISTS)
    seen_lists, seen_nodes, result, open_summary = set(), set(), [], []
    for row in lists:
        _need(_exact(row, {"key", "title", "nodes"}) and alias(row["key"], "list") and
              row["key"] in selected.selected_scope and row["key"] not in seen_lists and
              _text(row["title"]) and type(row["nodes"]) is list)
        seen_lists.add(row["key"])
        parents = {}
        for node in row["nodes"]:
            due, done = _node(node, v2=v2, today=today, seen=seen_nodes)
            _need(len(seen_nodes) <= MAX_GRAPH_NODES)
            parents[node["key"]] = node["parentKey"]
            if not done:
                if v2:
                    flat = {key: value for key, value in node.items() if key != "parentKey"}
                    flat.update({"listKey": row["key"], "listTitle": row["title"]})
                else:
                    flat = {"title": node["title"], "listTitle": row["title"], "dueDate": node["dueDate"], "group": node["group"]}
                open_summary.append(flat)
                if row["key"] != selected.habits_list_key and due == today:
                    result.append(_reminder_row(node, row["title"], today))
        for node, parent in parents.items():
            ancestry = {node}
            while parent is not None:
                _need(parent in parents and parent not in ancestry)
                ancestry.add(parent)
                _need(len(ancestry) <= 9)
                parent = parents[parent]
    _need(seen_lists == set(selected.selected_scope))
    # Reconcile existing reader's independently bounded flat representation.
    # A malformed empty/subset graph cannot hide current returned records.
    order = {"overdue": 0, "today": 1, "upcoming": 2, "undated": 3}
    if v2:
        open_summary.sort(key=lambda row: (order[row["recordGroup"]], row["dueDate"] or "", row["listTitle"], row["title"], row["key"]))
    else:
        open_summary.sort(key=lambda row: (order[row["group"]], row["dueDate"] or "", row["listTitle"], row["title"]))
    _need(type(observed.rows) is tuple and observed.rows == tuple(open_summary[:MAX_VISIBLE]) and
          observed.truncated == (len(open_summary) > MAX_VISIBLE))
    # Graph is the complete bounded *returned* node set even when legacy flat
    # rows were capped, but provider account/list/day coverage is still unknown.
    return result, len(result) > MAX_VISIBLE


def _flat_today(observed, selected, today):
    # Legacy v1 flat rows have only listTitle and no task/list aliases. Never
    # guess the Habits identity from name or fabricate a stable task key.
    _need(type(observed) is CurrentItems and type(observed.rows) is tuple and len(observed.rows) <= MAX_VISIBLE)
    seen, result = set(), []
    for row in observed.rows:
        _need(_exact(row, V2_ROW_KEYS) and alias(row["listKey"], "list") and
              row["listKey"] in selected.selected_scope and _text(row["listTitle"]))
        node = {key: value for key, value in row.items() if key not in {"listKey", "listTitle"}}
        node["parentKey"] = None
        due, done = _node(node, v2=True, today=today, seen=seen)
        _need(not done)  # CurrentItems.rows is explicitly the open-record view.
        if row["listKey"] != selected.habits_list_key and due == today:
            result.append(_reminder_row(node, row["listTitle"], today))
    return result, observed.truncated or len(result) > MAX_VISIBLE


def _reminders(selected, observation, zone_name, zone, now, today):
    try:
        _need(type(selected) is ReminderSelection and _binding(selected.binding_id) and scope_valid(selected.selected_scope))
    except (TypeError, ValueError, AttributeError):
        return _unavailable("not-authorized")
    if not alias(selected.habits_list_key, "list"):
        return _unavailable("habits-designation-required")
    if type(observation) is not VerifiedReminderObservation:
        return _unavailable("snapshot-unavailable")
    try:
        observed = observation.observed
        _need(observation.binding_id == selected.binding_id and type(observed) in {OpenItems, CurrentItems} and
              observed.scope == selected.selected_scope and observed.time_zone == zone_name and type(observed.truncated) is bool)
        ttl = _ttl(observed.observed_at, now, zone, FRESH_MS)
        if not ttl:
            return {"status": "stale"}
        if observed.tree is not None:
            items, truncated = _tree_today(observed, selected, today)
        else:
            if type(observed) is OpenItems:
                return _unavailable("exact-list-identity-unavailable")
            items, truncated = _flat_today(observed, selected, today)
        items.sort(key=lambda row: (row["listTitle"].casefold(), row["title"].casefold(), row["key"]))
        return {**_ready(observed.observed_at, ttl, "unknown", items[:MAX_VISIBLE], truncated),
                "habitsExcluded": True}
    except (TypeError, ValueError, OverflowError, KeyError):
        return _unavailable("snapshot-unavailable")


def project_today(*, time_zone: str, now: datetime,
                  calendar_grant: CalendarGrant | None = None,
                  calendar: VerifiedCalendarObservation | None = None,
                  reminder_selection: ReminderSelection | None = None,
                  reminders: VerifiedReminderObservation | None = None):
    """Pure Today wire; both sources independently available, no new reads.

    Server establishes all grants, scope identities, clock and observations.
    No scope/clock can be a public tool argument. Invalid top-level home time
    zone/time makes the entire projection unavailable; never use fake today.
    """
    try:
        _need(_text(time_zone, 80))
        zone = ZoneInfo(time_zone)
        _utc(now)
        today = now.astimezone(zone).date()
    except (TypeError, ValueError, OverflowError, KeyError, AttributeError):
        return {"schemaVersion": 1, "view": "today-agenda", "status": "unavailable"}
    return {"schemaVersion": 1, "view": "today-agenda", "day": today.isoformat(),
            "timeZone": time_zone,
            "events": _events(calendar_grant, calendar, time_zone, zone, now, today),
            "reminders": _reminders(reminder_selection, reminders, time_zone, zone, now, today)}
