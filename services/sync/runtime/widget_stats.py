"""Read-only owner-approved selected-reminders widget snapshot projection.

No provider calls or writes. The deployment, not an MCP or HTTP caller,
chooses the single trusted snapshot path. No path is configured by default.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import stat
from typing import Literal, TypedDict
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

MAX_BYTES = 4096
MAX_AGE = timedelta(minutes=15)
MAX_COUNT = 4096
MAX_STREAK = 36500
UTC = timezone.utc

Availability = Literal["ready", "unavailable", "stale"]
State = Literal["complete", "in_progress", "not_started", "unknown"]


class WidgetStats(TypedDict):
    schemaVersion: Literal[1]
    kind: Literal["waypoint.widget-stats"]
    availability: Availability
    observed_at: str | None
    date: str | None
    timezone: str | None
    scheduled_total: int | None
    done: int | None
    streak_days: int | None
    state: State
    synthetic: Literal[False]


def _empty(availability: Availability = "unavailable") -> WidgetStats:
    return {
        "schemaVersion": 1, "kind": "waypoint.widget-stats",
        "availability": availability, "observed_at": None, "date": None,
        "timezone": None, "scheduled_total": None, "done": None,
        "streak_days": None, "state": "unknown", "synthetic": False,
    }


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate snapshot field")
        result[key] = value
    return result


def _constant(_):
    raise ValueError("nonfinite snapshot number")


def _read_snapshot(path: str | Path) -> bytes:
    path = Path(path)
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise ValueError("snapshot path must be absolute and canonical")
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    # The dedicated private directory is opened before its file. A pathname
    # replacement cannot redirect reads to a different directory after open.
    parent = os.open(path.parent, flags | os.O_DIRECTORY)
    try:
        info = os.fstat(parent)
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise ValueError("invalid snapshot directory")
        fd = os.open(path.name, flags, dir_fd=parent)
        try:
            before = os.fstat(fd)
            if (not stat.S_ISREG(before.st_mode) or before.st_uid != os.geteuid()
                    or before.st_nlink != 1 or stat.S_IMODE(before.st_mode) != 0o600
                    or not 1 <= before.st_size <= MAX_BYTES):
                raise ValueError("invalid snapshot file")
            data = bytearray()
            while len(data) <= MAX_BYTES:
                chunk = os.read(fd, MAX_BYTES + 1 - len(data))
                if not chunk:
                    break
                data.extend(chunk)
            after = os.fstat(fd)
            def identity(info):
                return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns,
                        info.st_ctime_ns, info.st_uid, info.st_nlink, info.st_mode)
            if len(data) != before.st_size or identity(before) != identity(after):
                raise ValueError("snapshot changed during read")
            return bytes(data)
        finally:
            os.close(fd)
    finally:
        os.close(parent)


def _integer(value, upper: int) -> bool:
    return type(value) is int and 0 <= value <= upper


def _timestamp(value) -> datetime:
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?Z", value
    ):
        raise ValueError("invalid timestamp")
    return datetime.fromisoformat(value[:-1] + "+00:00")


def _project(data: bytes, now: datetime) -> WidgetStats:
    value = json.loads(data.decode("utf-8"), object_pairs_hook=_unique,
                       parse_constant=_constant)
    expected = set(_empty()) | {"source"}
    if not isinstance(value, dict) or set(value) != expected:
        raise ValueError("invalid snapshot schema")
    if (type(value["schemaVersion"]) is not int or value["schemaVersion"] != 1
            or value["kind"] != "waypoint.widget-stats"
            or value["source"] != "selected-reminders"
            or value["synthetic"] is not False):
        raise ValueError("invalid source identity")
    availability = value["availability"]
    if availability == "unavailable" or availability == "stale":
        if any(value[key] is not None for key in (
            "observed_at", "date", "timezone", "scheduled_total", "done", "streak_days"
        )) or value["state"] != "unknown":
            raise ValueError("nonready snapshot contains statistics")
        return _empty(availability)
    if availability != "ready":
        raise ValueError("invalid availability")
    observed = _timestamp(value["observed_at"])
    zone = value["timezone"]
    if (not isinstance(zone, str) or len(zone) > 80
            or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_+-]*(?:/[A-Za-z0-9_+-]+)*", zone)
            or zone.startswith(("posix/", "right/")) or zone in {"localtime", "Factory"}):
        raise ValueError("invalid timezone")
    tz = ZoneInfo(zone)
    day = value["date"]
    if not isinstance(day, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", day):
        raise ValueError("invalid selected date")
    selected_date = date.fromisoformat(day)
    if selected_date != observed.astimezone(tz).date() or observed > now:
        raise ValueError("inconsistent observation time")
    total, done, streak = value["scheduled_total"], value["done"], value["streak_days"]
    if not _integer(total, MAX_COUNT) or not _integer(done, total):
        raise ValueError("invalid scheduled count")
    if streak is not None and not _integer(streak, MAX_STREAK):
        raise ValueError("invalid confirmed streak")
    state = ("unknown" if total == 0 else "complete" if done == total
             else "not_started" if done == 0 else "in_progress")
    if value["state"] != state:
        raise ValueError("inconsistent completion state")
    if now - observed > MAX_AGE or selected_date != now.astimezone(tz).date():
        return _empty("stale")
    return {
        "schemaVersion": 1, "kind": "waypoint.widget-stats",
        "availability": "ready", "observed_at": value["observed_at"],
        "date": day, "timezone": zone, "scheduled_total": total, "done": done,
        "streak_days": streak, "state": state, "synthetic": False,
    }


def get_widget_stats(snapshot_path: str | Path | None = None, *,
                     now: datetime | None = None) -> WidgetStats:
    """Project a dedicated trusted local file; missing/invalid input is unavailable.

    A null streak is not zero. A ready empty schedule is not a full day.
    A synthetic-tagged source never becomes live. Never log file contents.
    """
    if snapshot_path is None:
        return _empty()
    current = now if now is not None else datetime.now(UTC)
    try:
        if not isinstance(current, datetime) or current.utcoffset() is None:
            return _empty()
        return _project(_read_snapshot(snapshot_path), current.astimezone(UTC))
    except (OSError, ValueError, OverflowError, RuntimeError, TypeError, ZoneInfoNotFoundError):
        return _empty()
