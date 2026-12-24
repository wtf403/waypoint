"""Pure, fixture-only selected-reminders summary -> widget stats candidate.

No provider calls, file writes, account authentication, logging, or live-source
constructor. Every result is synthetic and rejected by the trusted runtime.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import re
from zoneinfo import ZoneInfo

SOURCE = "synthetic-fixture"
MAX_COUNT = 4096
MAX_HISTORY = 3660
MAX_AGE = timedelta(minutes=15)
UTC = timezone.utc
_ID = re.compile(r"[A-Za-z0-9_.:\-]{1,128}")
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_STAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?Z")
_ZONE = re.compile(r"[A-Za-z][A-Za-z0-9_+-]*(?:/[A-Za-z0-9_+-]+)*")


def _empty(availability="unavailable"):
    return {
        "schemaVersion": 1, "kind": "waypoint.widget-stats",
        "source": SOURCE, "synthetic": True, "availability": availability,
        "observed_at": None, "date": None, "timezone": None,
        "scheduled_total": None, "done": None, "streak_days": None,
        "state": "unknown",
    }


def _require(condition):
    if not condition:
        raise ValueError("Invalid fixture projection input")


def _id(value):
    return type(value) is str and _ID.fullmatch(value) is not None


def _title(value):
    return (type(value) is str and 0 < len(value) <= 256
            and all(ord(x) >= 32 and ord(x) != 127 for x in value))


def _day(value):
    _require(type(value) is str and _DAY.fullmatch(value) is not None)
    return date.fromisoformat(value)


def _stamp(value):
    _require(type(value) is str and _STAMP.fullmatch(value) is not None)
    return datetime.fromisoformat(value[:-1] + "+00:00")


def _zone(value):
    _require(type(value) is str and len(value) <= 80 and _ZONE.fullmatch(value)
             and not value.startswith(("posix/", "right/"))
             and value not in {"localtime", "Factory"})
    return ZoneInfo(value)


def _shape(value, keys):
    return type(value) is dict and set(value) == set(keys)


def _source(value):
    return (value["source"] == SOURCE and type(value["schema_version"]) is int
            and value["schema_version"] == 1)


def _scope(selected_ids):
    _require(type(selected_ids) is tuple and 0 < len(selected_ids) <= 64
             and all(_id(x) for x in selected_ids)
             and len(set(selected_ids)) == len(selected_ids))
    return set(selected_ids)


def _current_counts(selected_ids, list_result, task_results, day, observed):
    selected = _scope(selected_ids)
    _require(_shape(list_result, ("source", "schema_version", "items"))
             and _source(list_result))
    lists = list_result["items"]
    _require(type(lists) is list and len(lists) == len(selected))
    found = set()
    for row in lists:
        _require(_shape(row, ("id", "title")) and _id(row["id"])
                 and row["id"] in selected and row["id"] not in found
                 and _title(row["title"]))
        found.add(row["id"])
    _require(found == selected)
    _require(type(task_results) is tuple and len(task_results) == len(selected))
    seen_lists = set()
    total, done, examined = 0, 0, 0
    for response in task_results:
        _require(_shape(response, ("source", "schema_version", "list_id", "hierarchy", "items"))
                 and _source(response))
        lid = response["list_id"]
        _require(_id(lid) and lid in selected and lid not in seen_lists
                 and response["hierarchy"] in {"unavailable", "verified-bounded-snapshot"})
        seen_lists.add(lid)
        tasks = response["items"]
        _require(type(tasks) is list and len(tasks) <= 200)
        seen_tasks = set()
        for row in tasks:
            examined += 1
            _require(examined <= MAX_COUNT)
            _require(_shape(row, ("id", "list_id", "title", "due_date", "completed",
                                  "completed_at", "parent_id"))
                     and _id(row["id"]) and row["id"] not in seen_tasks
                     and row["list_id"] == lid and _title(row["title"])
                     and type(row["completed"]) is bool)
            seen_tasks.add(row["id"])
            # Parent/child counting policy hasn't been approved. Never silently
            # double-count a hierarchy; unsupported hierarchy here counts
            # explicitly selected date-due task rows, not assumed leaves.
            _require(row["parent_id"] is None)
            due = None if row["due_date"] is None else _day(row["due_date"])
            completed_at = row["completed_at"]
            if completed_at is not None:
                _require(row["completed"] and _stamp(completed_at) <= observed)
            # Undated and other-date rows are outside this explicit schedule.
            if due == day:
                total += 1
                done += int(row["completed"])
    _require(seen_lists == selected and done <= total <= MAX_COUNT)
    return done, total


def _history_streak(history, selected_ids, timezone_name, now, day,
                    done, total):
    """Separate verified history; invalid/insufficient history is unknown."""
    if history is None:
        return None
    try:
        _require(_shape(history, ("source", "schema_version", "observed_at",
                                  "timezone", "selected_ids", "days"))
                 and _source(history) and history["timezone"] == timezone_name
                 and type(history["selected_ids"]) is tuple
                 and _scope(history["selected_ids"]) == _scope(selected_ids))
        observed = _stamp(history["observed_at"])
        tz = _zone(timezone_name)
        _require(observed <= now and now - observed <= MAX_AGE
                 and observed.astimezone(tz).date() == day)
        rows = history["days"]
        _require(type(rows) is list and 0 < len(rows) <= MAX_HISTORY)
        expected_day = day - timedelta(days=1)
        current = int(total > 0 and done == total)
        # Validate all rows, including entries beyond the first break. A gap,
        # duplicate, future/current row, or unknown history is never inferred.
        ledger = []
        for row in rows:
            _require(_shape(row, ("date", "state"))
                     and _day(row["date"]) == expected_day
                     and row["state"] in {"complete", "incomplete", "rest", "unknown"})
            ledger.append(row["state"])
            expected_day -= timedelta(days=1)
        for state in ledger:
            if state == "unknown":
                return None
            if state == "incomplete":
                return current
            if state == "complete":
                current += 1
            # Rest is a confirmed off-day; neither increment nor break.
        # Without a known preceding break or known inception boundary, the
        # exact earlier streak is unproved. Never report this as the full count.
        return None
    except (ValueError, TypeError, KeyError, OverflowError, RuntimeError):
        return None


def project_fixture(*, selected_ids, list_result, task_results, observed_at,
                    timezone_name, now, schedule_coverage_verified=False,
                    verified_history=None):
    """Project only documented fixture output and injected fixture metadata.

    A future trusted native producer must establish authorization and snapshot
    coverage separately. This module cannot issue a live value or publish it.
    """
    try:
        _require(type(schedule_coverage_verified) is bool
                 and schedule_coverage_verified
                 and isinstance(now, datetime) and now.utcoffset() is not None)
        now = now.astimezone(UTC)
        observed = _stamp(observed_at)
        tz = _zone(timezone_name)
        day = observed.astimezone(tz).date()
        _require(observed <= now)
        if now-observed > MAX_AGE or day != now.astimezone(tz).date():
            return _empty("stale")
        done,total = _current_counts(selected_ids, list_result, task_results, day, observed)
        streak = _history_streak(verified_history, selected_ids, timezone_name,
                                 now, day, done, total)
        state = ("unknown" if total == 0 else "complete" if done == total
                 else "not_started" if done == 0 else "in_progress")
        return {
            "schemaVersion": 1, "kind": "waypoint.widget-stats",
            "source": SOURCE, "synthetic": True, "availability": "ready",
            "observed_at": observed_at, "date": day.isoformat(), "timezone": timezone_name,
            "scheduled_total": total, "done": done, "streak_days": streak,
            "state": state,
        }
    except (ValueError, TypeError, KeyError, OverflowError, RuntimeError):
        return _empty()
