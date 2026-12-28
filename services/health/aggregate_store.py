"""Optional Noop daily aggregate store. No listeners, grants, device reads or scheduling.

The issuer must construct trusted request-bound contexts only after separate
owner consent, normal native authorization, and reviewed producer binding.
The existing Apple widget.stats.read scope is never accepted here.
"""
from __future__ import annotations
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime,timedelta,timezone
from hashlib import sha256
from pathlib import Path
from zoneinfo import ZoneInfo
import json,os,sqlite3,stat,time
from .daily_aggregate_contract import (METRICS,SOURCE,MAX_DAYS,MAX_GRANT_SECONDS,
    TrustedAggregateGrant,VerifiedAggregatePublisher,validate_upload,
    InvalidAggregate,ident,rev,civil,REQUEST_ID)

MANAGE='health.aggregate.consent.manage'
OWNER='owner-health-aggregate-control'
READER='plugin-health-aggregate-reader'
MAX_RECEIPTS=512
class AggregateStoreError(ValueError):pass

def need(ok,code='unavailable'):
    if not ok:raise AggregateStoreError(code)
def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(value):return sha256(canonical(value).encode()).hexdigest()

@dataclass(frozen=True)
class VerifiedAggregateOwner:
    owner_ref:str
    consent_ref:str
    session_ref:str
    scopes:frozenset[str]
    channel:str
    authenticated:bool=False
    request_bound:bool=False
    explicit_owner_submit:bool=False

@dataclass(frozen=True)
class VerifiedAggregateReader:
    owner_ref:str
    consent_ref:str
    session_ref:str
    scopes:frozenset[str]
    channel:str
    authenticated:bool=False
    request_bound:bool=False

SCHEMA='''
CREATE TABLE IF NOT EXISTS aggregate_grants (
 owner TEXT NOT NULL, consent TEXT NOT NULL, producer TEXT NOT NULL,
 revision TEXT NOT NULL, metric TEXT NOT NULL, method TEXT NOT NULL,
 zone TEXT NOT NULL, first_day TEXT NOT NULL, consented INTEGER NOT NULL,
 expires INTEGER NOT NULL, plugin_read INTEGER NOT NULL CHECK(plugin_read IN(0,1)),
 PRIMARY KEY(owner,consent), UNIQUE(owner,metric));
CREATE TABLE IF NOT EXISTS aggregate_days (
 owner TEXT NOT NULL, consent TEXT NOT NULL, day TEXT NOT NULL,
 value_tenths INTEGER, version INTEGER NOT NULL CHECK(version>=1),
 deleted INTEGER NOT NULL CHECK(deleted IN(0,1)),
 PRIMARY KEY(owner,consent,day),
 CHECK((deleted=1 AND value_tenths IS NULL) OR (deleted=0 AND value_tenths IS NOT NULL)));
CREATE TABLE IF NOT EXISTS aggregate_receipts (
 owner TEXT NOT NULL, consent TEXT NOT NULL, request_id TEXT NOT NULL, day TEXT NOT NULL,
 actor TEXT NOT NULL, action TEXT NOT NULL, digest TEXT NOT NULL, result TEXT NOT NULL,
 PRIMARY KEY(owner,consent,request_id));
CREATE TABLE IF NOT EXISTS aggregate_revoked (
 owner TEXT NOT NULL, consent TEXT NOT NULL, PRIMARY KEY(owner,consent));
'''

class AggregateStore:
    def __init__(self,path:Path,*,approved_revisions:frozenset[str],clock=time.time):
        need(os.geteuid()!=0 and type(path) is type(Path()) and path.is_absolute() and path.parent.resolve()==path.parent
             and type(approved_revisions) is frozenset and bool(approved_revisions) and all(rev(x) for x in approved_revisions))
        try:
            d=path.parent.lstat();need(stat.S_ISDIR(d.st_mode) and d.st_uid==os.geteuid() and stat.S_IMODE(d.st_mode)==0o700)
            try:
                f=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW|os.O_CLOEXEC,0o600);os.close(f)
            except FileExistsError:pass
        except OSError:raise AggregateStoreError('unavailable') from None
        self.path=path;self.approved_revisions=approved_revisions;self.clock=clock
        with self.db() as db:db.executescript(SCHEMA)
    @contextmanager
    def db(self):
        db=None
        try:
            d=self.path.parent.lstat();s=self.path.lstat()
            need(self.path.parent.resolve()==self.path.parent and stat.S_ISDIR(d.st_mode) and d.st_uid==os.geteuid() and stat.S_IMODE(d.st_mode)==0o700)
            need(stat.S_ISREG(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o600 and s.st_nlink==1)
            db=sqlite3.connect(self.path,timeout=2);db.row_factory=sqlite3.Row
            db.execute('PRAGMA secure_delete=ON');db.execute('PRAGMA journal_mode=DELETE');db.execute('PRAGMA busy_timeout=2000')
            with db:yield db
        except (sqlite3.Error,OSError):raise AggregateStoreError('unavailable') from None
        finally:
            if db is not None:db.close()
    def now(self):
        n=self.clock();need(type(n) in (int,float) and 0<=n<2**53);return int(n)
    @staticmethod
    def owner(ctx):
        need(type(ctx) is VerifiedAggregateOwner and ctx.authenticated is True and ctx.request_bound is True
             and ctx.explicit_owner_submit is True and ctx.channel==OWNER and type(ctx.scopes) is frozenset and ctx.scopes==frozenset((MANAGE,))
             and all(ident(v) for v in (ctx.owner_ref,ctx.consent_ref,ctx.session_ref)), 'unauthorized')
    @staticmethod
    def reader(ctx,metric):
        need(type(metric) is str and metric in METRICS,'unauthorized')
        need(type(ctx) is VerifiedAggregateReader and ctx.authenticated is True and ctx.request_bound is True and ctx.channel==READER
             and type(ctx.scopes) is frozenset and ctx.scopes==frozenset((METRICS[metric][5],))
             and all(ident(v) for v in (ctx.owner_ref,ctx.consent_ref,ctx.session_ref)),'unauthorized')
    @staticmethod
    def key(ctx):return ctx.owner_ref,ctx.consent_ref
    @staticmethod
    def grant(db,ctx,now):
        g=db.execute('SELECT * FROM aggregate_grants WHERE owner=? AND consent=?',AggregateStore.key(ctx)).fetchone()
        need(g is not None and now<g['expires'],'unauthorized');return g
    @staticmethod
    def policy(g):
        return TrustedAggregateGrant(g['owner'],g['consent'],g['producer'],g['revision'],g['metric'],g['method'],g['zone'],g['first_day'],g['consented'],g['expires'],True,True)
    @staticmethod
    def purge(db,owner,consent):
        # Consent ID is a server-owned opaque revocation tombstone, not a reading.
        for tab in ('aggregate_days','aggregate_receipts','aggregate_grants'):db.execute('DELETE FROM '+tab+' WHERE owner=? AND consent=?',(owner,consent))
        db.execute('INSERT OR IGNORE INTO aggregate_revoked VALUES(?,?)',(owner,consent))
    @staticmethod
    def prune(db,g,now):
        today=datetime.fromtimestamp(now,ZoneInfo(g['zone'])).date();first=(today-timedelta(days=MAX_DAYS)).isoformat()
        for table in ('aggregate_days','aggregate_receipts'):db.execute('DELETE FROM '+table+' WHERE owner=? AND consent=? AND day<?',(g['owner'],g['consent'],first))
        return today
    def consent(self,ctx,*,metric,producer_ref,producer_revision,time_zone,expires_at,allow_plugin_read):
        self.owner(ctx);now=self.now()
        need(type(metric) is str and metric in METRICS and ident(producer_ref) and rev(producer_revision) and producer_revision in self.approved_revisions
             and type(expires_at) is int and now<expires_at<=now+MAX_GRANT_SECONDS and type(time_zone) is str and 0<len(time_zone)<=128 and type(allow_plugin_read) is bool,'invalid')
        try:zone=ZoneInfo(time_zone)
        except (ValueError,KeyError):raise AggregateStoreError('invalid') from None
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE');now=self.now();need(now<expires_at<=now+MAX_GRANT_SECONDS,'invalid')
            for g in db.execute('SELECT consent FROM aggregate_grants WHERE owner=? AND expires<=?',(ctx.owner_ref,now)).fetchall():self.purge(db,ctx.owner_ref,g['consent'])
            need(db.execute('SELECT 1 FROM aggregate_revoked WHERE owner=? AND consent=?',self.key(ctx)).fetchone() is None,'unauthorized')
            need(db.execute('SELECT 1 FROM aggregate_grants WHERE owner=? AND (metric=? OR consent=?)',(ctx.owner_ref,metric,ctx.consent_ref)).fetchone() is None,'conflict')
            first=(datetime.fromtimestamp(now,zone).date()+timedelta(days=1)).isoformat();method=METRICS[metric][0]
            db.execute('INSERT INTO aggregate_grants VALUES(?,?,?,?,?,?,?,?,?,?,?)',(*self.key(ctx),producer_ref,producer_revision,metric,method,time_zone,first,now,expires_at,int(allow_plugin_read)))
            return {'status':'opted_in','metric':metric,'method':method,'firstDay':first,'allowPluginRead':allow_plugin_read}
    def upload(self,ctx,raw):
        # Reject untrusted caller shape before opening the owner store.
        need(type(ctx) is VerifiedAggregatePublisher and ctx.authenticated is True and ctx.request_bound is True and all(ident(v) for v in (ctx.owner_ref,ctx.consent_ref,ctx.session_ref)),'unauthorized')
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE');now=self.now();g=self.grant(db,ctx,now)
            try:v=validate_upload(raw,ctx,self.policy(g),now=now,approved_revisions=self.approved_revisions)
            except InvalidAggregate:raise AggregateStoreError('unauthorized_or_invalid') from None
            self.prune(db,g,now);key=self.key(ctx);h=digest(['upload',v.day,v.expected_version,v.metric,v.value_tenths,v.method,v.producer_revision]);old=db.execute('SELECT * FROM aggregate_receipts WHERE owner=? AND consent=? AND request_id=?',(*key,v.request_id)).fetchone()
            if old:
                need((old['actor'],old['action'],old['digest'])==(g['producer'],'upload',h),'request_conflict');return {**json.loads(old['result']),'replay':True}
            row=db.execute('SELECT * FROM aggregate_days WHERE owner=? AND consent=? AND day=?',(*key,v.day)).fetchone();need((row['version'] if row else 0)==v.expected_version,'conflict');need(row is None or row['deleted']==0,'deleted')
            need(db.execute('SELECT COUNT(*) FROM aggregate_receipts WHERE owner=? AND consent=?',key).fetchone()[0]<MAX_RECEIPTS,'limited')
            version=v.expected_version+1;result={'status':'saved','version':version}
            db.execute('INSERT INTO aggregate_days VALUES(?,?,?,?,?,0) ON CONFLICT(owner,consent,day) DO UPDATE SET value_tenths=excluded.value_tenths,version=excluded.version,deleted=0',(*key,v.day,v.value_tenths,version))
            db.execute('INSERT INTO aggregate_receipts VALUES(?,?,?,?,?,?,?,?)',(*key,v.request_id,v.day,g['producer'],'upload',h,canonical(result)))
            return {**result,'replay':False}
    def read(self,ctx,metric):
        self.reader(ctx,metric)
        with self.db() as db:
            db.execute('BEGIN');now=self.now();g=self.grant(db,ctx,now);need(g['plugin_read']==1 and g['metric']==metric and g['revision'] in self.approved_revisions,'unauthorized')
            method,unit,lo,hi,_,_=METRICS[metric];need(g['method']==method)
            today=datetime.fromtimestamp(now,ZoneInfo(g['zone'])).date();first=max(g['first_day'],(today-timedelta(days=MAX_DAYS)).isoformat())
            rows=db.execute('SELECT day,value_tenths FROM aggregate_days WHERE owner=? AND consent=? AND deleted=0 AND day>=? AND day<? ORDER BY day',(*self.key(ctx),first,today.isoformat())).fetchall();need(len(rows)<=MAX_DAYS and all(type(r['value_tenths']) is int and lo<=r['value_tenths']<=hi for r in rows))
            return {'schemaVersion':1,'view':'health','status':'ready','metric':metric,'unit':unit,'source':SOURCE,'method':method,'producerRevision':g['revision'],'timeZone':g['zone'],'observedAt':datetime.fromtimestamp(now,timezone.utc).isoformat().replace('+00:00','Z'),'expiresInMs':min(60_000,(g['expires']-now)*1000),'firstDay':g['first_day'],'today':today.isoformat(),'rows':[{'day':r['day'],'valueTenths':r['value_tenths']} for r in rows]}
    def delete_day(self,ctx,*,day,request_id,expected_version):
        self.owner(ctx);need(type(request_id) is str and REQUEST_ID.fullmatch(request_id) is not None and type(expected_version) is int and 1<=expected_version<2**53-2,'invalid')
        try:d=civil(day)
        except InvalidAggregate:raise AggregateStoreError('invalid') from None
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE');now=self.now();g=self.grant(db,ctx,now);today=self.prune(db,g,now);need(civil(g['first_day'])<=d<today and (today-d).days<=MAX_DAYS,'invalid')
            key=self.key(ctx);h=digest(['delete',day,expected_version]);old=db.execute('SELECT * FROM aggregate_receipts WHERE owner=? AND consent=? AND request_id=?',(*key,request_id)).fetchone()
            if old:
                need((old['actor'],old['action'],old['digest'])==(ctx.session_ref,'delete',h),'request_conflict');return {**json.loads(old['result']),'replay':True}
            row=db.execute('SELECT version,deleted FROM aggregate_days WHERE owner=? AND consent=? AND day=?',(*key,day)).fetchone();need(row is not None and row['deleted']==0 and row['version']==expected_version,'conflict')
            db.execute('DELETE FROM aggregate_receipts WHERE owner=? AND consent=? AND day=?',(*key,day));need(db.execute('SELECT COUNT(*) FROM aggregate_receipts WHERE owner=? AND consent=?',key).fetchone()[0]<MAX_RECEIPTS,'limited');version=expected_version+1;result={'status':'deleted','version':version}
            db.execute('UPDATE aggregate_days SET value_tenths=NULL,version=?,deleted=1 WHERE owner=? AND consent=? AND day=?',(version,*key,day));db.execute('INSERT INTO aggregate_receipts VALUES(?,?,?,?,?,?,?,?)',(*key,request_id,day,ctx.session_ref,'delete',h,canonical(result)));return {**result,'replay':False}
    def revoke(self,ctx):
        self.owner(ctx)
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE');key=self.key(ctx)
            if db.execute('SELECT 1 FROM aggregate_revoked WHERE owner=? AND consent=?',key).fetchone():return {'status':'revoked'}
            need(db.execute('SELECT 1 FROM aggregate_grants WHERE owner=? AND consent=?',key).fetchone() is not None,'unauthorized');self.purge(db,*key);return {'status':'revoked'}
    def purge_expired(self):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE');now=self.now()
            for g in db.execute('SELECT * FROM aggregate_grants').fetchall():
                if g['expires']<=now:self.purge(db,g['owner'],g['consent'])
                else:self.prune(db,g,now)
