"""Synthetic-first daily sleep-total store. No listener, native token handling or provider.
Only trusted future composition may construct verified contexts or approved consents.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timedelta, date
from hashlib import sha256
from pathlib import Path
from zoneinfo import ZoneInfo
import json, os, re, sqlite3, stat, time
from contextlib import contextmanager

UPLOAD="health.sleep.daily.upload"
READ="health.sleep.daily.read"
MANAGE="health.sleep.consent.manage"
MAX_DAYS=30
MAX_RECEIPTS=512
MAX_GRANT_SECONDS=30*86400
ID=re.compile(r"[A-Za-z0-9_.:-]{1,128}")
REV=re.compile(r"[a-f0-9]{64}")
SOURCE="noop-computed"
METHOD="noop-main-sleep-minutes-v1"
PUBLISHER="native-health-publisher"
PLUGIN="plugin-health-reader"
OWNER_CONTROL="owner-health-control"
CHANNEL_FOR_SCOPE={UPLOAD:PUBLISHER,READ:PLUGIN,MANAGE:OWNER_CONTROL}
REQUEST_ID=re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")

class SyncError(ValueError):
    pass

def need(ok,code="unavailable"):
    if not ok:raise SyncError(code)

def ident(x):return type(x) is str and ID.fullmatch(x) is not None
def revision(x):return type(x) is str and REV.fullmatch(x) is not None
def civil(x):
    need(type(x) is str and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",x))
    try:return date.fromisoformat(x)
    except ValueError:raise SyncError("unavailable") from None
def encode(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
def digest(x):return sha256(encode(x).encode()).hexdigest()

@dataclass(frozen=True)
class VerifiedContext:
    owner_ref:str
    consent_ref:str
    session_ref:str
    scopes:frozenset[str]
    channel:str
    authenticated:bool=False
    request_bound:bool=False
    explicit_owner_submit:bool=False
    producer_ref:str|None=None
    producer_revision:str|None=None

SCHEMA="""
CREATE TABLE IF NOT EXISTS sleep_grants(
 owner TEXT NOT NULL, consent TEXT NOT NULL, producer TEXT NOT NULL, revision TEXT NOT NULL,
 zone TEXT NOT NULL, first_day TEXT NOT NULL, expires INTEGER NOT NULL,
 plugin_read INTEGER NOT NULL CHECK(plugin_read IN (0,1)),
 PRIMARY KEY(owner,consent), UNIQUE(owner));
CREATE TABLE IF NOT EXISTS revoked(
 owner TEXT NOT NULL, consent TEXT NOT NULL, PRIMARY KEY(owner,consent));
CREATE TABLE IF NOT EXISTS sleep_days(
 owner TEXT NOT NULL, consent TEXT NOT NULL, day TEXT NOT NULL,
 minutes INTEGER, version INTEGER NOT NULL CHECK(version>=1),
 deleted INTEGER NOT NULL CHECK(deleted IN (0,1)),
 PRIMARY KEY(owner,consent,day),
 CHECK((deleted=1 AND minutes IS NULL) OR (deleted=0 AND minutes>=1 AND minutes<=1440)));
CREATE TABLE IF NOT EXISTS receipts(
 owner TEXT NOT NULL, consent TEXT NOT NULL, request_id TEXT NOT NULL, day TEXT NOT NULL,
 actor_ref TEXT NOT NULL, action TEXT NOT NULL, digest TEXT NOT NULL, result TEXT NOT NULL,
 PRIMARY KEY(owner,consent,request_id));
"""

class HealthSleepStore:
    def __init__(self,path:Path,*,approved_revisions:frozenset[str],clock=time.time):
        # Dedicated nonroot owner, no tool-selected path, symlink or shared dir.
        need(os.geteuid()!=0 and type(path) is type(Path()) and path.is_absolute() and
             path.parent.resolve()==path.parent and type(approved_revisions) is frozenset and
             bool(approved_revisions) and all(revision(x) for x in approved_revisions))
        self.path=path;self.clock=clock;self.approved_revisions=approved_revisions
        parent=path.parent.lstat()
        need(stat.S_ISDIR(parent.st_mode) and parent.st_uid==os.geteuid() and stat.S_IMODE(parent.st_mode)==0o700)
        try:
            fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW|os.O_CLOEXEC,0o600);os.close(fd)
        except FileExistsError:pass
        with self.db() as db:db.executescript(SCHEMA)
    @contextmanager
    def db(self):
        db=None
        try:
            s=self.path.lstat()
            need(stat.S_ISREG(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o600 and s.st_nlink==1)
            db=sqlite3.connect(self.path,timeout=3);db.row_factory=sqlite3.Row
            db.execute("PRAGMA secure_delete=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            with db:yield db
        except (sqlite3.Error,OSError):raise SyncError("unavailable") from None
        finally:
            if db is not None:db.close()
    def now(self):
        n=self.clock();need(type(n) in (int,float) and 0<=n<2**53)
        return int(n)
    def context(self,ctx,scope,explicit=False):
        need(type(ctx) is VerifiedContext and ctx.authenticated is True and ctx.request_bound is True and
             all(ident(x) for x in (ctx.owner_ref,ctx.consent_ref,ctx.session_ref)) and
             type(ctx.scopes) is frozenset and ctx.scopes==frozenset((scope,)) and
             ctx.channel==CHANNEL_FOR_SCOPE[scope] and
             (not explicit or ctx.explicit_owner_submit is True),"unauthorized")
    def grant(self,db,ctx,scope,now,explicit=False):
        self.context(ctx,scope,explicit)
        g=db.execute("SELECT * FROM sleep_grants WHERE owner=? AND consent=?",(ctx.owner_ref,ctx.consent_ref)).fetchone()
        need(g is not None and now<g["expires"],"unauthorized")
        if scope==UPLOAD:
            need(ctx.producer_ref==g["producer"] and ctx.producer_revision==g["revision"] and
                 ctx.producer_revision in self.approved_revisions,"unauthorized")
        if scope==READ:
            need(g["plugin_read"]==1 and g["revision"] in self.approved_revisions,"unauthorized")
        return g
    def consent(self,ctx,*,producer_ref,producer_revision,time_zone,expires_at,allow_plugin_read):
        """Existing verified owner explicitly chooses one new producer/metric. No transport."""
        self.context(ctx,MANAGE,True);now=self.now()
        need(ident(producer_ref) and revision(producer_revision) and producer_revision in self.approved_revisions and
             type(expires_at) is int and 0<expires_at-now<=MAX_GRANT_SECONDS and type(time_zone) is str and
             len(time_zone)<=80 and type(allow_plugin_read) is bool)
        try:tz=ZoneInfo(time_zone)
        except Exception:raise SyncError("unavailable") from None
        # No backfill, earliest full logical day is tomorrow after opt-in.
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            now=self.now();need(now<expires_at,"unauthorized")
            # Expired data cannot block a fresh explicit consent. Preserve the old
            # opaque revocation tombstone so an old context is never reactivated.
            expired=db.execute("SELECT consent FROM sleep_grants WHERE owner=? AND expires<=?",(ctx.owner_ref,now)).fetchall()
            for row in expired:self._purge(db,ctx.owner_ref,row["consent"])
            need(db.execute("SELECT 1 FROM revoked WHERE owner=? AND consent=?",(ctx.owner_ref,ctx.consent_ref)).fetchone() is None,"unauthorized")
            need(db.execute("SELECT 1 FROM sleep_grants WHERE owner=?",(ctx.owner_ref,)).fetchone() is None,"conflict")
            first=(datetime.fromtimestamp(now,tz).date()+timedelta(days=1)).isoformat()
            db.execute("INSERT INTO sleep_grants VALUES(?,?,?,?,?,?,?,?)",(ctx.owner_ref,ctx.consent_ref,producer_ref,producer_revision,time_zone,first,expires_at,int(allow_plugin_read)))
            return {"status":"opted_in","source":SOURCE,"method":METHOD,"firstDay":first,"allowPluginRead":allow_plugin_read}
    def _expire_rows(self,db,g,now):
        today=datetime.fromtimestamp(now,ZoneInfo(g["zone"])).date()
        earliest=(today-timedelta(days=MAX_DAYS)).isoformat()
        k=(g["owner"],g["consent"],earliest)
        db.execute("DELETE FROM sleep_days WHERE owner=? AND consent=? AND day<?",k)
        db.execute("DELETE FROM receipts WHERE owner=? AND consent=? AND day<?",k)
        return today
    def _payload(self,p,delete=False):
        need(type(p) is dict and set(p)==({"schemaVersion","requestId","day","expectedVersion"} if delete else
             {"schemaVersion","requestId","day","expectedVersion","totalSleepMinutes"}),"invalid")
        need(type(p["schemaVersion"]) is int and p["schemaVersion"]==1 and type(p["requestId"]) is str and REQUEST_ID.fullmatch(p["requestId"]) is not None and
             type(p["expectedVersion"]) is int and 0<=p["expectedVersion"]<2**53-2,"invalid")
        try:civil(p["day"])
        except SyncError:raise SyncError("invalid") from None
        if not delete:need(type(p["totalSleepMinutes"]) is int and 1<=p["totalSleepMinutes"]<=1440,"invalid")
    def mutate(self,ctx,p,*,delete=False):
        """Explicit delete requires manage+owner confirm. Only aggregate upload otherwise."""
        self.context(ctx,MANAGE if delete else UPLOAD,delete)
        self._payload(p,delete);now=self.now();action="delete" if delete else "upload";req=p["requestId"]
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            now=self.now()
            g=self.grant(db,ctx,MANAGE if delete else UPLOAD,now,delete)
            today=self._expire_rows(db,g,now);day=civil(p["day"])
            need(civil(g["first_day"])<=day<today and (today-day).days<=MAX_DAYS,"outside_window")
            # Stable trusted publisher/consent across same-producer token renewals,
            # owner confirmation session for explicit deletion. No raw token.
            actor=ctx.session_ref if delete else g["producer"]
            key=(ctx.owner_ref,ctx.consent_ref)
            hash_=digest([action,p])
            prior=db.execute("SELECT * FROM receipts WHERE owner=? AND consent=? AND request_id=?",(*key,req)).fetchone()
            if prior:
                need((prior["actor_ref"],prior["action"],prior["digest"])==(actor,action,hash_),"request_conflict")
                return {**json.loads(prior["result"]),"replay":True}
            row=db.execute("SELECT * FROM sleep_days WHERE owner=? AND consent=? AND day=?",(*key,p["day"])).fetchone()
            need((row["version"] if row else 0)==p["expectedVersion"],"conflict")
            need(row is None or row["deleted"]==0,"deleted")
            # No absent-row deletion: it would create an undesired tombstone.
            need(not delete or row is not None,"conflict")
            if delete:
                # Erase old upload request digests/receipts for the deleted day;
                # tombstone still rejects later stale queue items under this grant.
                db.execute("DELETE FROM receipts WHERE owner=? AND consent=? AND day=?",(*key,p["day"]))
            n=db.execute("SELECT COUNT(*) FROM receipts WHERE owner=? AND consent=?",key).fetchone()[0]
            need(n<MAX_RECEIPTS,"limit")
            version=p["expectedVersion"]+1
            result={"status":"deleted" if delete else "saved","version":version}
            db.execute("""INSERT INTO sleep_days VALUES(?,?,?,?,?,?) ON CONFLICT(owner,consent,day)
            DO UPDATE SET minutes=excluded.minutes,version=excluded.version,deleted=excluded.deleted""",
              (*key,p["day"],None if delete else p["totalSleepMinutes"],version,int(delete)))
            db.execute("INSERT INTO receipts VALUES(?,?,?,?,?,?,?,?)",(*key,req,p["day"],actor,action,hash_,encode(result)))
            return {**result,"replay":False}
    def read(self,ctx):
        """Requires separately verified read scope, not publisher or widget token."""
        self.context(ctx,READ)
        now=self.now()
        with self.db() as db:
            db.execute("BEGIN")
            now=self.now()
            g=self.grant(db,ctx,READ,now)
            today=datetime.fromtimestamp(now,ZoneInfo(g["zone"])).date()
            first=max((today-timedelta(days=MAX_DAYS)).isoformat(),g["first_day"])
            rows=db.execute("SELECT day,minutes FROM sleep_days WHERE owner=? AND consent=? AND deleted=0 AND day>=? AND day<? ORDER BY day",
                            (ctx.owner_ref,ctx.consent_ref,first,today.isoformat())).fetchall()
            # This freshness is a short-lived authorized UI snapshot, not a
            # statement that the historical sleep measurement was just recorded.
            now_at=datetime.fromtimestamp(now,ZoneInfo("UTC")).isoformat().replace("+00:00","Z")
            return {"schemaVersion":1,"view":"health","status":"ready","metric":"main_sleep_minutes","unit":"min","source":SOURCE,
                    "method":METHOD,"producerRevision":g["revision"],"timeZone":g["zone"],
                    "observedAt":now_at,"expiresInMs":min(60000,(g["expires"]-now)*1000),
                    "firstDay":g["first_day"],"today":today.isoformat(),
                    "rows":[{"day":r["day"],"totalSleepMinutes":r["minutes"]} for r in rows]}
    @staticmethod
    def _purge(db,owner,consent):
        for table in ("sleep_days","receipts","sleep_grants"):
            db.execute("DELETE FROM "+table+" WHERE owner=? AND consent=?",(owner,consent))
        db.execute("INSERT OR IGNORE INTO revoked VALUES(?,?)",(owner,consent))
    def revoke(self,ctx):
        self.context(ctx,MANAGE,True)
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE");k=(ctx.owner_ref,ctx.consent_ref)
            if db.execute("SELECT 1 FROM revoked WHERE owner=? AND consent=?",k).fetchone():return {"status":"revoked"}
            need(db.execute("SELECT 1 FROM sleep_grants WHERE owner=? AND consent=?",k).fetchone() is not None,"unauthorized")
            self._purge(db,*k);return {"status":"revoked"}
    def purge_expired(self):
        """Future internal retention maintenance only, no scheduled job here."""
        now=self.now()
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            rows=db.execute("SELECT * FROM sleep_grants").fetchall()
            for g in rows:
                if g["expires"]<=now:self._purge(db,g["owner"],g["consent"])
                else:self._expire_rows(db,g,now)
