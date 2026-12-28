"""Parked existing-only Goals reads; no writer, registration, or default path.

A future trusted composition must explicitly select an existing private
read-only filesystem view of the app-owned database. The writer retains its
original writable view. A SQLite read-only connection and query_only alone
are not a filesystem write fence. This module never configures a mount or
opens any database on import.
"""
from __future__ import annotations

from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3
import stat
import time
from zoneinfo import ZoneInfo

from .goals_store import (
    GoalsError,
    GoalsStore,
    READ,
    SCHEMA,
    VerifiedGoalsContext,
    _authorized,
    _private_dir,
    _private_file,
    _verify_schema,
    need,
)

_READ_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
_SIDECARS = ("-wal", "-shm", "-journal")
# Well above any valid reviewed projection or row, below unbounded SQLite blobs.
_MAX_SQLITE_VALUE = 1024 * 1024
_MAX_SNAPSHOT_SECONDS = 2.0
_LIFE_IDENTITY = {"schemaVersion": 1, "kind": "waypoint.goals.life-areas"}
_STORAGE_FAILURES = (GoalsError, OSError, sqlite3.Error, ValueError, TypeError,
                     KeyError, RuntimeError, OverflowError)


def _require_readonly_view(path):
    """Require actual filesystem enforcement, not a user/config boolean."""
    flag = getattr(os, "ST_RDONLY", 0)
    need(type(flag) is int and flag > 0 and
         bool(os.statvfs(path.parent).f_flag & flag) and
         bool(os.statvfs(path).f_flag & flag), "invalid_storage")


def _trusted_ancestors(path):
    # No symlink or directory controlled by another ordinary user can swap
    # this private file or parent out from under the selected read-only view.
    # The dedicated parent and file have stronger checks below.
    for ancestor in path.parent.parents:
        st = ancestor.lstat()
        need(stat.S_ISDIR(st.st_mode) and st.st_uid in (0, os.geteuid()) and
             not (stat.S_IMODE(st.st_mode) & 0o022),
             "invalid_storage")


def _fd_identity(st):
    need(stat.S_ISREG(st.st_mode) and st.st_uid == os.geteuid() and
         stat.S_IMODE(st.st_mode) == 0o600 and st.st_nlink == 1,
         "invalid_storage")
    return st.st_dev, st.st_ino


def _existing_rollback_identity(path, directory_identity):
    """Read only bounded format metadata; reject existing recovery sidecars."""
    _trusted_ancestors(path)
    need(_private_dir(path.parent) == directory_identity, "invalid_storage")
    file_identity = _private_file(path)
    _require_readonly_view(path)
    for suffix in _SIDECARS:
        try:
            path.with_name(path.name + suffix).lstat()
        except FileNotFoundError:
            continue
        raise GoalsError("invalid_storage")

    fd = os.open(path, _READ_FLAGS)
    try:
        need(_fd_identity(os.fstat(fd)) == file_identity, "invalid_storage")
        header = os.read(fd, 100)
        # Rollback format (1/1), not WAL (2/2). Never open an unsupported
        # format with settings that could initiate recovery or a checkpoint.
        need(len(header) == 100 and header[:16] == b"SQLite format 3\x00" and
             header[18:20] == b"\x01\x01" and
             _fd_identity(os.fstat(fd)) == file_identity, "invalid_storage")
    finally:
        os.close(fd)
    _trusted_ancestors(path)
    need(_private_dir(path.parent) == directory_identity and
         _private_file(path) == file_identity, "invalid_storage")
    _require_readonly_view(path)
    return file_identity


def _existing_schema(db):
    # Retain the exact writer application_id/schema version/SQL contract.
    _verify_schema(db)
    # Use GLOB for the literal internal-table prefix. This additionally
    # rejects unrelated user objects hidden by a LIKE underscore wildcard.
    indexes = {(name, i) for name in SCHEMA
               for i in range(1, 3 if name in ("milestones", "life_reviews") else 2)}
    expected = ({("table", name, name) for name in SCHEMA} |
                {("index", f"sqlite_autoindex_{name}_{i}", name)
                 for name, i in indexes})
    rows = db.execute("SELECT type,name,tbl_name,sql FROM sqlite_schema").fetchall()
    need(len(rows) == len(expected) and
         {(r["type"], r["name"], r["tbl_name"]) for r in rows} == expected and
         all(r["sql"] is None for r in rows if r["type"] == "index"),
         "invalid_storage")


class ExistingGoalsReadStore:
    """Separate read adapter; deliberately no mutable GoalsStore inheritance."""

    def __init__(self, path: Path, *, time_zone: str, clock=time.time):
        need(os.geteuid() != 0 and isinstance(path, Path) and path.is_absolute()
             and type(time_zone) is str and 0 < len(time_zone) <= 100
             and callable(clock), "invalid_storage")
        self._path = path
        self._clock = clock
        try:
            self._zone = ZoneInfo(time_zone)
            self._zone_name = time_zone
            self._dir_identity = _private_dir(path.parent)
            self._file_identity = _existing_rollback_identity(
                path, self._dir_identity)
        except _STORAGE_FAILURES:
            raise GoalsError("invalid_storage") from None
        # No SQLite connection or owner row query at optional bind time.
        # Schema is verified on the explicitly authorized selected read.

    # Reuse the writer's reviewed READ projection and validators verbatim,
    # but never instantiate it, inherit it, or use its writable _db method.
    _now = GoalsStore._now
    _read_goal_row = staticmethod(GoalsStore._read_goal_row)
    _read_milestone_row = staticmethod(GoalsStore._read_milestone_row)

    def _recheck(self):
        need(_existing_rollback_identity(self._path, self._dir_identity) ==
             self._file_identity, "invalid_storage")

    @contextmanager
    def _db(self):
        db = None
        try:
            self._recheck()
            db = sqlite3.connect(self._path.as_uri() + "?mode=ro&cache=private",
                                 uri=True, timeout=0.25, isolation_level=None)
            self._recheck()
            db.row_factory = sqlite3.Row
            # Bound corrupt/unexpected rows before decoding them. In addition
            # to the short lock timeout, interrupt an excessive SQL scan.
            need(hasattr(db, "setlimit") and hasattr(sqlite3, "SQLITE_LIMIT_LENGTH"),
                 "invalid_storage")
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, _MAX_SQLITE_VALUE)
            need(db.getlimit(sqlite3.SQLITE_LIMIT_LENGTH) <= _MAX_SQLITE_VALUE,
                 "invalid_storage")
            deadline = time.monotonic() + _MAX_SNAPSHOT_SECONDS
            db.set_progress_handler(lambda: int(time.monotonic() >= deadline), 1000)
            # All three pragmas change connection-local policy only.
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA temp_store=MEMORY")
            need(db.execute("PRAGMA query_only").fetchone()[0] == 1 and
                 db.execute("PRAGMA trusted_schema").fetchone()[0] == 0 and
                 db.execute("PRAGMA temp_store").fetchone()[0] == 2 and
                 db.execute("PRAGMA journal_mode").fetchone()[0] == "delete",
                 "invalid_storage")
            _existing_schema(db)
            yield db
            # Both existing projection functions start one read transaction.
            # Verify schema again inside that snapshot before releasing it.
            need(db.in_transaction, "unavailable")
            _existing_schema(db)
            self._recheck()
            db.execute("COMMIT")
        except _STORAGE_FAILURES:
            if db is not None and db.in_transaction:
                try:
                    db.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
            raise GoalsError("unavailable") from None
        finally:
            if db is not None:
                try:
                    db.close()
                except sqlite3.Error:
                    raise GoalsError("unavailable") from None

    def _read_context(self, ctx):
        # This is the independently verified server-internal context, never
        # a tool argument. Narrow the read service to read-only authority.
        # No generic MCP grant is a private UI-origin proof. Until the
        # distinct app-only gateway exists, permit only a trusted explicit
        # first-party owner-browser selection, never an ambient read.
        need(type(ctx) is VerifiedGoalsContext and
             ctx.scopes == frozenset((READ,)) and
             ctx.transport == "owner-browser" and ctx.explicit_user_action is True,
             "unauthorized")
        _authorized(ctx, self._now(), "read")

    def read(self, ctx):
        self._read_context(ctx)
        result = GoalsStore.read(self, ctx)
        self._read_context(ctx)
        return result

    def read_life_areas(self, ctx):
        self._read_context(ctx)
        result = GoalsStore.read_life_areas(self, ctx)
        self._read_context(ctx)
        return result


class ExistingGoalsReadBinding:
    """Default-off optional lane with fixed failure envelopes; no mutators."""

    def __init__(self, store=None, *, configuration_failed=False):
        self._store = store if type(store) is ExistingGoalsReadStore else None
        self._failure = configuration_failed is True

    def read(self, ctx):
        if self._store is None:
            return {"status": "unavailable" if self._failure else "disconnected",
                    "view": "goals"}
        try:
            return self._store.read(ctx)
        except _STORAGE_FAILURES:
            return {"status": "unavailable", "view": "goals"}

    def read_life_areas(self, ctx):
        if self._store is None:
            return _LIFE_IDENTITY | {
                "status": "unavailable" if self._failure else "disconnected"}
        try:
            return self._store.read_life_areas(ctx)
        except _STORAGE_FAILURES:
            return _LIFE_IDENTITY | {"status": "unavailable"}


def bind_existing_goals_readonly(*, enabled=False, path=None, time_zone=None,
                                clock=time.time):
    """Parked composition only. No environment reader or actual caller.

    A future gateway must separately verify the owner-selected read before
    calling the binding. The explicit operator flag is only a local storage
    enablement gate, not owner consent or request authority.
    """
    if enabled is not True:
        return ExistingGoalsReadBinding()
    try:
        return ExistingGoalsReadBinding(ExistingGoalsReadStore(
            path, time_zone=time_zone, clock=clock))
    except _STORAGE_FAILURES:
        return ExistingGoalsReadBinding(configuration_failed=True)
