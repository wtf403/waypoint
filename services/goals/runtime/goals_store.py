"""Private Waypoint Goals store, source-only; never registered by this module.

The owning gateway must construct VerifiedGoalsContext *after* verifying its
owner, issuer, audience, session, scope, request binding and (for writes) a
first-party explicit user gesture/confirmation. It is not a wire schema.
No default path, real provider call, authentication or scope registration.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import stat
import time
import unicodedata
from zoneinfo import ZoneInfo

READ = "goals.read"
WRITE = "goals.write"
AUDIENCE = "waypoint-goals-private-v1"
MAX_ID = 2**52 - 1
MAX_VERSION = 2**53 - 2
MAX_GOALS = 120
MAX_MILESTONES = 120
PAGE_LIMIT = 30
# Conservative bound under the current private gateway response cap, even if
# a future MCP host duplicates structured content as escaped text.
MAX_READ_BYTES = 240 * 1024
INTENT_TTL = 300
MAX_INTENTS = 16
MAX_RECEIPTS = 4096
APP_ID = 0x57475031  # WGP1; this is a dedicated database, not app data.
SCHEMA_VERSION = 2  # new source-only schema; existing v1 DB fails closed, no implicit migration
LIFE_AREAS = ("health","mind","career","money","learning","partner","family","friends","home","rest","community","purpose")
HORIZONS = ("near","year","multi-year")
MAX_LIFE_REVIEWS = 120
OPAQUE = re.compile(r"[A-Za-z0-9_-]{8,128}", re.ASCII)
NONCE = re.compile(r"[A-Za-z0-9_-]{43}", re.ASCII)
ACTIONS = {
    "create_goal": ("title", "targetDate"),
    "update_goal": ("goalId", "expectedVersion", "title", "targetDate"),
    "add_milestone": ("goalId", "expectedVersion", "title", "completionCriterion", "dueDate"),
    "update_milestone": ("goalId", "milestoneId", "expectedVersion", "title", "completionCriterion", "dueDate"),
    "set_milestone_done": ("goalId", "milestoneId", "expectedVersion", "done"),
    "set_goal_plan": ("goalId", "expectedVersion", "areaId", "horizon"),
    "record_life_review": ("reviewDate", "ratings"),
}


class GoalsError(Exception):
    """Only a fixed machine status; never SQL, titles, owner refs or secrets."""


def need(ok, code="invalid_input"):
    if not ok:
        raise GoalsError(code)


@dataclass(frozen=True)
class VerifiedGoalsContext:
    owner_ref: str
    session_ref: str
    scopes: frozenset[str]
    audience: str
    expires_at: int
    transport: str
    authenticated: bool = False
    request_bound: bool = False
    explicit_user_action: bool = False


def _opaque(value):
    return type(value) is str and OPAQUE.fullmatch(value) is not None


def _id(value):
    need(type(value) is int and 1 <= value <= MAX_ID)
    return value


def _version(value):
    need(type(value) is int and 0 <= value <= MAX_VERSION)
    return value


def _label(value, limit):
    need(type(value) is str and len(value) <= 2 * limit)
    result = value.strip()
    # Match JavaScript length semantics and reject control/surrogate and bidi
    # override characters without stripping legitimate international scripts.
    need(bool(result) and not any(unicodedata.category(c) in ("Cc", "Cs") or
         c in "\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069" for c in value))
    need(len(result.encode("utf-16-le")) // 2 <= limit)
    return result


def _day(value):
    if value is None:
        return value
    need(type(value) is str and len(value) == 10 and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value))
    try:
        need(date.fromisoformat(value).isoformat() == value)
    except ValueError:
        raise GoalsError("invalid_input") from None
    return value


def _ratings(value):
    # Missing is None, not zero. Only explicit owner-authored satisfaction.
    need(type(value) is dict and set(value) == set(LIFE_AREAS) and
         any(v is not None for v in value.values()) and
         all(v is None or (type(v) is int and 1 <= v <= 10) for v in value.values()))
    return {area: value[area] for area in LIFE_AREAS}


def _area(value):
    need(value is None or (type(value) is str and value in LIFE_AREAS))
    return value


def _horizon(value):
    need(value is None or (type(value) is str and value in HORIZONS))
    return value


def _payload(action, payload):
    need(type(action) is str and action in ACTIONS and type(payload) is dict
         and set(payload) == set(ACTIONS[action]))
    normalized = {}
    for key, value in payload.items():
        if key in ("goalId", "milestoneId"):
            normalized[key] = _id(value)
        elif key == "expectedVersion":
            normalized[key] = _version(value)
        elif key == "title":
            normalized[key] = _label(value, 160 if action.endswith("goal") else 120)
        elif key == "completionCriterion":
            normalized[key] = _label(value, 160)
        elif key in ("targetDate", "dueDate"):
            normalized[key] = _day(value)
        elif key == "done":
            need(type(value) is bool)
            normalized[key] = value
        elif key == "reviewDate":
            normalized[key] = _day(value)
            need(normalized[key] is not None)
        elif key == "ratings":
            normalized[key] = _ratings(value)
        elif key == "areaId":
            normalized[key] = _area(value)
        elif key == "horizon":
            normalized[key] = _horizon(value)
    return normalized


def _digest(action, normalized):
    return sha256(json.dumps([action, normalized], sort_keys=True, separators=(",", ":"),
                            ensure_ascii=True).encode("ascii")).hexdigest()


def _nonce_hash(value):
    need(type(value) is str and NONCE.fullmatch(value) is not None, "invalid_intent")
    return sha256(value.encode("ascii")).hexdigest()


def _authorized(ctx, now, phase):
    need(type(ctx) is VerifiedGoalsContext and ctx.authenticated is True and
         ctx.request_bound is True and _opaque(ctx.owner_ref) and _opaque(ctx.session_ref) and
         ctx.audience == AUDIENCE and type(ctx.expires_at) is int and now < ctx.expires_at <= now + 3600 and
         type(ctx.scopes) is frozenset and ctx.scopes <= frozenset((READ, WRITE)) and READ in ctx.scopes,
         "unauthorized")
    if phase == "read":
        need(ctx.transport in ("mcp-bearer", "owner-browser"), "unauthorized")
    else:
        # Management metadata and proposals are first-party owner browser only.
        # A confirmed write has a distinct, server-verified authority.
        need(WRITE in ctx.scopes and ctx.explicit_user_action is True and
             ctx.transport == ("owner-confirmation" if phase == "commit" else "owner-browser"),
             "unauthorized")
    return ctx.owner_ref, ctx.session_ref


SCHEMA = {
    "goals": """CREATE TABLE goals(
        owner TEXT NOT NULL, id INTEGER NOT NULL CHECK(id BETWEEN 1 AND 4503599627370495),
        title TEXT NOT NULL, target_date TEXT, version INTEGER NOT NULL CHECK(version BETWEEN 0 AND 9007199254740990),
        PRIMARY KEY(owner,id))""",
    "milestones": """CREATE TABLE milestones(
        owner TEXT NOT NULL, goal_id INTEGER NOT NULL,
        id INTEGER NOT NULL CHECK(id BETWEEN 1 AND 4503599627370495), position INTEGER NOT NULL CHECK(position>0),
        title TEXT NOT NULL, criterion TEXT NOT NULL, due_date TEXT, done INTEGER NOT NULL CHECK(done IN (0,1)),
        PRIMARY KEY(owner,goal_id,id), UNIQUE(owner,goal_id,position),
        FOREIGN KEY(owner,goal_id) REFERENCES goals(owner,id) ON DELETE RESTRICT)""",
    "goal_plans": """CREATE TABLE goal_plans(
        owner TEXT NOT NULL, goal_id INTEGER NOT NULL, area_id TEXT, horizon TEXT,
        PRIMARY KEY(owner,goal_id),
        FOREIGN KEY(owner,goal_id) REFERENCES goals(owner,id) ON DELETE RESTRICT)""",
    "life_reviews": """CREATE TABLE life_reviews(
        owner TEXT NOT NULL, id INTEGER NOT NULL CHECK(id BETWEEN 1 AND 4503599627370495),
        review_date TEXT NOT NULL, ratings_json TEXT NOT NULL,
        PRIMARY KEY(owner,id), UNIQUE(owner,review_date))""",
    "intents": """CREATE TABLE intents(
        owner TEXT NOT NULL, request_id TEXT NOT NULL, session_ref TEXT NOT NULL,
        action TEXT NOT NULL, digest TEXT NOT NULL, nonce_hash TEXT NOT NULL, expires_at INTEGER NOT NULL,
        PRIMARY KEY(owner,request_id))""",
    "receipts": """CREATE TABLE receipts(
        owner TEXT NOT NULL, request_id TEXT NOT NULL, session_ref TEXT NOT NULL,
        action TEXT NOT NULL, digest TEXT NOT NULL, nonce_hash TEXT NOT NULL, result_json TEXT NOT NULL,
        PRIMARY KEY(owner,request_id))""",
}


def _normalized_sql(sql):
    return " ".join(sql.split()) if type(sql) is str else ""


def _verify_schema(db):
    rows = db.execute("SELECT type,name,sql FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'").fetchall()
    need(db.execute("PRAGMA application_id").fetchone()[0] == APP_ID and
         db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION and
         {(r["type"], r["name"], _normalized_sql(r["sql"])) for r in rows} ==
         {("table", name, _normalized_sql(sql)) for name, sql in SCHEMA.items()}, "invalid_storage")


def _private_dir(path):
    s = path.lstat()
    need(stat.S_ISDIR(s.st_mode) and s.st_uid == os.geteuid() and
         stat.S_IMODE(s.st_mode) == 0o700 and path.resolve(strict=True) == path, "invalid_storage")
    return s.st_dev, s.st_ino


def _private_file(path):
    s = path.lstat()
    need(stat.S_ISREG(s.st_mode) and s.st_nlink == 1 and s.st_uid == os.geteuid()
         and stat.S_IMODE(s.st_mode) == 0o600 and path.resolve(strict=True) == path, "invalid_storage")
    return s.st_dev, s.st_ino


class GoalsStore:
    def __init__(self, path: Path, *, time_zone: str, clock=time.time):
        # The operator, not a tool argument, supplies a dedicated private path
        # and timezone. Reject root, symlinks/hardlinks, shared directories.
        need(os.geteuid() != 0 and isinstance(path, Path) and path.is_absolute() and
             type(time_zone) is str and 0 < len(time_zone) <= 100 and callable(clock), "invalid_storage")
        self._path = path
        self._clock = clock
        try:
            self._zone = ZoneInfo(time_zone)
            self._zone_name = time_zone
            parent = path.parent
            self._dir_identity = _private_dir(parent)
            created = False
            try:
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
                os.close(fd)
                created = True
            except FileExistsError:
                pass
            self._file_identity = _private_file(path)
            with self._db(check_schema=False) as db:
                if created:
                    db.execute("BEGIN IMMEDIATE")
                    need(db.execute("SELECT count(*) FROM sqlite_schema").fetchone()[0] == 0 and
                         db.execute("PRAGMA application_id").fetchone()[0] == 0 and
                         db.execute("PRAGMA user_version").fetchone()[0] == 0, "invalid_storage")
                    for sql in SCHEMA.values():
                        db.execute(sql)
                    db.execute(f"PRAGMA application_id={APP_ID}")
                    db.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
                _verify_schema(db)
        except (OSError, ValueError, KeyError, sqlite3.Error):
            raise GoalsError("invalid_storage") from None

    @contextmanager
    def _db(self, check_schema=True):
        db = None
        try:
            need(_private_dir(self._path.parent) == self._dir_identity and
                 _private_file(self._path) == self._file_identity, "invalid_storage")
            db = sqlite3.connect(self._path.as_uri() + "?mode=rw", uri=True, timeout=2.0, isolation_level=None)
            db.row_factory = sqlite3.Row
            need(_private_dir(self._path.parent) == self._dir_identity and
                 _private_file(self._path) == self._file_identity, "invalid_storage")
            db.execute("PRAGMA foreign_keys=ON")
            if check_schema:
                _verify_schema(db)
            db.execute("PRAGMA secure_delete=ON")
            yield db
            if db.in_transaction:
                db.execute("COMMIT")
        except GoalsError:
            if db is not None and db.in_transaction:
                try:
                    db.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
            raise
        except (OSError, sqlite3.Error, ValueError, TypeError, OverflowError):
            if db is not None and db.in_transaction:
                try:
                    db.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
            raise GoalsError("unavailable") from None
        finally:
            if db is not None:
                db.close()

    def _now(self):
        n = self._clock()
        need(type(n) in (int, float) and 0 <= n <= 253402300799, "unavailable")
        return int(n)

    @staticmethod
    def _goal(db, owner, goal_id):
        row = db.execute("SELECT id,title,target_date,version FROM goals WHERE owner=? AND id=?",
                         (owner, goal_id)).fetchone()
        need(row is not None, "not_found")
        return row

    @staticmethod
    def _milestone(db, owner, goal_id, milestone_id):
        row = db.execute("SELECT id,title,criterion,due_date,done,position FROM milestones WHERE owner=? AND goal_id=? AND id=?",
                         (owner, goal_id, milestone_id)).fetchone()
        need(row is not None, "not_found")
        return row

    @staticmethod
    def _read_goal_row(row):
        need(_label(row["title"], 160) == row["title"], "unavailable")
        _version(row["version"])
        return _id(row["id"]), row["title"], _day(row["target_date"])

    @staticmethod
    def _read_milestone_row(row):
        need(_label(row["title"], 120) == row["title"] and _label(row["criterion"], 160) == row["criterion"] and
             type(row["done"]) is int and row["done"] in (0, 1) and type(row["position"]) is int and
             1 <= row["position"] <= MAX_MILESTONES, "unavailable")
        return {"id": _id(row["id"]), "title": row["title"], "completionCriterion": row["criterion"],
                "done": bool(row["done"]), "dueDate": _day(row["due_date"])}

    def read(self, ctx: VerifiedGoalsContext):
        """Exactly the existing dashboard Goals v2 read envelope; no edit fields."""
        now = self._now()
        owner, _ = _authorized(ctx, now, "read")
        with self._db() as db:
            db.execute("BEGIN")
            goals = db.execute("SELECT id,title,target_date,version FROM goals WHERE owner=? "
                               "ORDER BY target_date IS NULL,target_date,id LIMIT ?", (owner, MAX_GOALS + 1)).fetchall()
            need(len(goals) <= MAX_GOALS, "unavailable")
            items = []
            envelope = {"status": "ready", "schemaVersion": 2, "view": "goals",
                        "day": datetime.fromtimestamp(now, self._zone).date().isoformat(), "timeZone": self._zone_name,
                        "data": {"items": items, "truncated": False}}
            for row in goals[:PAGE_LIMIT]:
                goal_id, title, target = self._read_goal_row(row)
                rows = db.execute("SELECT id,title,criterion,due_date,done,position FROM milestones "
                                  "WHERE owner=? AND goal_id=? ORDER BY done,position,id LIMIT ?",
                                  (owner, goal_id, MAX_MILESTONES + 1)).fetchall()
                need(len(rows) <= MAX_MILESTONES, "unavailable")
                milestones = [self._read_milestone_row(r) for r in rows]
                need(len({m["id"] for m in milestones}) == len(milestones), "unavailable")
                done = sum(m["done"] for m in milestones)
                total = len(milestones)
                next_item = next((m for m in milestones if not m["done"]), None)
                progress = {"done": done, "total": total, "percent": (100 * done // total) if total else 0,
                            "items": milestones[:PAGE_LIMIT], "nextId": next_item["id"] if next_item else None,
                            # UI contract exists, but this projection is read-only;
                            # never imply that the current app can execute a write.
                            "canComplete": False}
                items.append({"id": goal_id, "title": title, "status": "active", "targetDate": target,
                              "milestones": progress})
                if len(json.dumps(envelope, ensure_ascii=True, separators=(",", ":"))) > MAX_READ_BYTES:
                    items.pop()
                    need(bool(items), "unavailable")
                    break
            envelope["data"]["truncated"] = len(goals) > len(items)
            return envelope

    def read_life_areas(self, ctx: VerifiedGoalsContext):
        """Separate optional selected-owner projection; no existing goals wire change."""
        owner, _ = _authorized(ctx, self._now(), "read")
        with self._db() as db:
            db.execute("BEGIN")
            latest = db.execute("SELECT review_date,ratings_json FROM life_reviews WHERE owner=? "
                                "ORDER BY review_date DESC LIMIT 1", (owner,)).fetchone()
            review = None
            if latest is not None:
                review = {"date": _day(latest["review_date"]),
                          "ratings": _ratings(json.loads(latest["ratings_json"]))}
            rows = db.execute("SELECT goal_id,area_id,horizon FROM goal_plans WHERE owner=? "
                              "ORDER BY goal_id LIMIT ?", (owner, MAX_GOALS + 1)).fetchall()
            need(len(rows) <= MAX_GOALS, "unavailable")
            plans = [{"goalId": _id(row["goal_id"]), "areaId": _area(row["area_id"]),
                      "horizon": _horizon(row["horizon"])} for row in rows]
            return {"schemaVersion": 1, "kind": "waypoint.goals.life-areas", "status": "ready",
                    "review": review, "plans": plans}

    def edit_version(self, ctx, goal_id):
        """Separate owner-browser management projection, not in Goals UI read."""
        now = self._now()
        owner, _ = _authorized(ctx, now, "edit")
        with self._db() as db:
            db.execute("BEGIN")
            row = self._goal(db, owner, _id(goal_id))
            self._read_goal_row(row)
            return {"goalId": row["id"], "version": row["version"]}

    def _target(self, db, owner, action, p):
        if action == "record_life_review":
            need(p["reviewDate"] <= datetime.fromtimestamp(self._now(), self._zone).date().isoformat())
            need(db.execute("SELECT count(*) FROM life_reviews WHERE owner=?", (owner,)).fetchone()[0] < MAX_LIFE_REVIEWS, "limit")
            need(db.execute("SELECT 1 FROM life_reviews WHERE owner=? AND review_date=?",
                            (owner, p["reviewDate"])).fetchone() is None, "review_date_conflict")
            return
        if action == "create_goal":
            need(db.execute("SELECT count(*) FROM goals WHERE owner=?", (owner,)).fetchone()[0] < MAX_GOALS, "limit")
            return
        row = self._goal(db, owner, p["goalId"])
        self._read_goal_row(row)
        need(row["version"] == p["expectedVersion"] and row["version"] < MAX_VERSION, "version_conflict")
        if "milestoneId" in p:
            self._read_milestone_row(self._milestone(db, owner, p["goalId"], p["milestoneId"]))
        if action == "add_milestone":
            need(db.execute("SELECT count(*) FROM milestones WHERE owner=? AND goal_id=?",
                            (owner, p["goalId"])).fetchone()[0] < MAX_MILESTONES, "limit")

    @staticmethod
    def _same(row, session, action, digest):
        return (row["session_ref"], row["action"], row["digest"]) == (session, action, digest)

    @staticmethod
    def _receipt(row, action):
        try:
            r = json.loads(row["result_json"])
            if action == "record_life_review":
                need(type(r) is dict and set(r) == {"action", "reviewId", "reviewDate"} and
                     r["action"] == action and _day(r["reviewDate"]) is not None, "unavailable")
                _id(r["reviewId"])
                return r
            need(type(r) is dict and set(r) == {"action", "goalId", "milestoneId", "version"} and
                 r["action"] == action, "unavailable")
            _id(r["goalId"])
            _version(r["version"])
            need((r["milestoneId"] is None) == (action.endswith("goal") or action == "set_goal_plan"), "unavailable")
            if r["milestoneId"] is not None:
                _id(r["milestoneId"])
            return r
        except (ValueError, TypeError, GoalsError):
            raise GoalsError("unavailable") from None

    def prepare(self, ctx, action, payload, request_id):
        now = self._now()
        owner, session = _authorized(ctx, now, "prepare")
        p = _payload(action, payload)
        need(_opaque(request_id))
        digest = _digest(action, p)
        nonce = secrets.token_urlsafe(32)
        hashed = _nonce_hash(nonce)
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            prev = db.execute("SELECT * FROM receipts WHERE owner=? AND request_id=?", (owner, request_id)).fetchone()
            if prev is not None:
                need(self._same(prev, session, action, digest), "request_conflict")
                return {"status": "already_committed", "receipt": self._receipt(prev, action)}
            current = db.execute("SELECT * FROM intents WHERE owner=? AND request_id=?", (owner, request_id)).fetchone()
            if current is not None:
                need(self._same(current, session, action, digest), "request_conflict")
            self._target(db, owner, action, p)
            db.execute("DELETE FROM intents WHERE owner=? AND expires_at<=?", (owner, now))
            need(db.execute("SELECT count(*) FROM intents WHERE owner=? AND request_id<>?", (owner, request_id)).fetchone()[0] < MAX_INTENTS, "limit")
            need(db.execute("SELECT count(*) FROM receipts WHERE owner=?", (owner,)).fetchone()[0] < MAX_RECEIPTS, "limit")
            # Same pending request re-prepares and retires old nonce. Store hash
            # only; neither raw nonce nor title payload persists in intent/receipt.
            expires = min(now + INTENT_TTL, ctx.expires_at)
            db.execute("INSERT INTO intents VALUES(?,?,?,?,?,?,?) ON CONFLICT(owner,request_id) DO UPDATE "
                       "SET nonce_hash=excluded.nonce_hash,expires_at=excluded.expires_at",
                       (owner, request_id, session, action, digest, hashed, expires))
            return {"status": "confirmation_required", "action": action, "requestId": request_id,
                    "confirmation": nonce, "expiresInMs": (expires - now) * 1000, "preview": p}

    @staticmethod
    def _new_id(db, owner, goal_id=None):
        for _ in range(10):
            candidate = secrets.randbelow(MAX_ID) + 1
            if goal_id is None:
                old = db.execute("SELECT 1 FROM goals WHERE owner=? AND id=?", (owner, candidate)).fetchone()
            else:
                old = db.execute("SELECT 1 FROM milestones WHERE owner=? AND goal_id=? AND id=?",
                                 (owner, goal_id, candidate)).fetchone()
            if old is None:
                return candidate
        raise GoalsError("unavailable")

    def _mutate(self, db, owner, action, p):
        self._target(db, owner, action, p)
        if action == "record_life_review":
            for _ in range(10):
                review_id = secrets.randbelow(MAX_ID) + 1
                if db.execute("SELECT 1 FROM life_reviews WHERE owner=? AND id=?",
                              (owner, review_id)).fetchone() is None:
                    break
            else:
                raise GoalsError("unavailable")
            db.execute("INSERT INTO life_reviews VALUES(?,?,?,?)", (owner, review_id,
                       p["reviewDate"], json.dumps(p["ratings"], sort_keys=True, separators=(",", ":"))))
            return {"action": action, "reviewId": review_id, "reviewDate": p["reviewDate"]}
        milestone_id = None
        if action == "create_goal":
            goal_id = self._new_id(db, owner)
            version = 0
            db.execute("INSERT INTO goals VALUES(?,?,?,?,?)", (owner, goal_id, p["title"], p["targetDate"], version))
        else:
            goal_id = p["goalId"]
            version = p["expectedVersion"] + 1
            if action == "update_goal":
                db.execute("UPDATE goals SET title=?,target_date=? WHERE owner=? AND id=?",
                           (p["title"], p["targetDate"], owner, goal_id))
            elif action == "set_goal_plan":
                if p["areaId"] is None and p["horizon"] is None:
                    db.execute("DELETE FROM goal_plans WHERE owner=? AND goal_id=?", (owner, goal_id))
                else:
                    db.execute("INSERT INTO goal_plans VALUES(?,?,?,?) ON CONFLICT(owner,goal_id) DO UPDATE "
                               "SET area_id=excluded.area_id,horizon=excluded.horizon",
                               (owner, goal_id, p["areaId"], p["horizon"]))
            elif action == "add_milestone":
                milestone_id = self._new_id(db, owner, goal_id)
                position = db.execute("SELECT COALESCE(max(position),0)+1 FROM milestones WHERE owner=? AND goal_id=?",
                                      (owner, goal_id)).fetchone()[0]
                need(1 <= position <= MAX_MILESTONES, "limit")
                db.execute("INSERT INTO milestones VALUES(?,?,?,?,?,?,?,0)",
                           (owner, goal_id, milestone_id, position, p["title"], p["completionCriterion"], p["dueDate"]))
            else:
                milestone_id = p["milestoneId"]
                if action == "update_milestone":
                    cursor = db.execute("UPDATE milestones SET title=?,criterion=?,due_date=? WHERE owner=? AND goal_id=? AND id=?",
                                        (p["title"], p["completionCriterion"], p["dueDate"], owner, goal_id, milestone_id))
                else:
                    cursor = db.execute("UPDATE milestones SET done=? WHERE owner=? AND goal_id=? AND id=?",
                                        (int(p["done"]), owner, goal_id, milestone_id))
                need(cursor.rowcount == 1, "not_found")
            need(db.execute("UPDATE goals SET version=? WHERE owner=? AND id=? AND version=?",
                            (version, owner, goal_id, p["expectedVersion"])).rowcount == 1, "version_conflict")
        return {"action": action, "goalId": goal_id, "milestoneId": milestone_id, "version": version}

    def commit(self, ctx, action, payload, request_id, confirmation):
        now = self._now()
        owner, session = _authorized(ctx, now, "commit")
        p = _payload(action, payload)
        need(_opaque(request_id))
        digest = _digest(action, p)
        hashed = _nonce_hash(confirmation)
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            previous = db.execute("SELECT * FROM receipts WHERE owner=? AND request_id=?", (owner, request_id)).fetchone()
            if previous is not None:
                need(self._same(previous, session, action, digest) and secrets.compare_digest(previous["nonce_hash"], hashed),
                     "request_conflict")
                return {"status": "already_committed", "receipt": self._receipt(previous, action)}
            row = db.execute("SELECT * FROM intents WHERE owner=? AND request_id=?", (owner, request_id)).fetchone()
            need(row is not None and row["expires_at"] > now and self._same(row, session, action, digest) and
                 secrets.compare_digest(row["nonce_hash"], hashed), "invalid_intent")
            need(db.execute("SELECT count(*) FROM receipts WHERE owner=?", (owner,)).fetchone()[0] < MAX_RECEIPTS, "limit")
            result = self._mutate(db, owner, action, p)
            # Durable receipt is bounded, IDs/action/version only. Do not erase
            # receipts automatically (would permit ambiguous retries to duplicate
            # writes); cap fail-closed until a separately reviewed maintenance path.
            db.execute("INSERT INTO receipts VALUES(?,?,?,?,?,?,?)", (owner, request_id, session, action, digest, hashed,
                       json.dumps(result, sort_keys=True, separators=(",", ":"))))
            need(db.execute("DELETE FROM intents WHERE owner=? AND request_id=?", (owner, request_id)).rowcount == 1,
                 "invalid_intent")
            return {"status": "committed", "receipt": result}


class GoalsReader:
    """Default-off composition. No runtime imports or public tool registration."""

    def __init__(self, *, enabled=False, store=None):
        self._store = store if enabled is True and type(store) is GoalsStore else None

    def read(self, ctx):
        if self._store is None:
            return {"status": "disconnected", "view": "goals"}
        try:
            return self._store.read(ctx)
        except GoalsError:
            return {"status": "unavailable", "view": "goals"}

    def read_life_areas(self, ctx):
        # Separate default-off view, never called incidentally by read(goals).
        identity = {"schemaVersion": 1, "kind": "waypoint.goals.life-areas"}
        if self._store is None:
            return identity | {"status": "disconnected"}
        try:
            return self._store.read_life_areas(ctx)
        except GoalsError:
            return identity | {"status": "unavailable"}
