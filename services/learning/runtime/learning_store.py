"""Owner-bound private Learning metadata. Optional source module; no listener.

No external URL requests, Drive reads, account credentials, or assessment
execution. Existing Waypoint startup does not instantiate this module.
A reviewed OAuth/host gateway must mint VerifiedOwnerContext from verified
server-side authority (never from a tool request or untrusted header).
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit, parse_qsl
from uuid import uuid4
import json
import os
import re
import secrets
import sqlite3
import stat
import time

READ="learning.read"
WRITE="learning.write"
MAX_FOLDERS=100
MAX_ITEMS=500
MAX_ACTIVE_INTENTS=20
MAX_RECEIPTS=2048
INTENT_TTL=120
OPAQUE=re.compile(r"[A-Za-z0-9_.:-]{1,128}")
NONCE=re.compile(r"[A-Za-z0-9_-]{43}")
FORBIDDEN_QUERY={"password","access_token","refresh_token","id_token","client_secret","api_key","apikey","signature","x-amz-signature","authorization","auth","token"}
ACTIONS={
    "create_folder":("title",),
    "create_item":("folderId","kind","title","url"),
    "rename_folder":("folderId","title","expectedVersion"),
    "update_item":("itemId","kind","title","url","expectedVersion"),
    "delete_item":("itemId","expectedVersion"),
    "delete_folder":("folderId","expectedVersion"),
}
DESTRUCTIVE=frozenset(("delete_item","delete_folder"))

class LearningError(ValueError):
    """Only generic error categories; no owner ID, input or URL in errors."""
    def __init__(self,code="unavailable"):
        self.code=code;super().__init__(code)

def need(ok,code="invalid"):
    if not ok:raise LearningError(code)

@dataclass(frozen=True)
class VerifiedOwnerContext:
    owner_ref:str
    session_ref:str
    scopes:frozenset[str]
    authenticated:bool=False
    # True only after existing gateway validates audience/app-only authority
    # and a nonambient OAuth bearer. Cookie-only requests are refused.
    request_bound:bool=False
    # True only for server-side verified form/confirmation path; never parse
    # this from an MCP argument. If host cannot evidence it, do not enable writes.
    explicit_user_submit:bool=False
    destructive_confirmed:bool=False
    transport:str="none"

def ident(x):return type(x) is str and OPAQUE.fullmatch(x) is not None
def _context(grant,write=False,action=None):
    # Owner-confirmation is a different internal authority, constructed only
    # AFTER separate normal owner-session, same-origin and single-use CSRF
    # confirmation. It may perform just these two non-destructive creates.
    # Raw cookie/browser claims and generic caller-declared flags remain denied.
    need(type(grant) is VerifiedOwnerContext and grant.authenticated is True and grant.request_bound is True and
         (grant.transport=="mcp-bearer" or (grant.transport=="owner-confirmation" and write and action in ("create_folder","create_item"))) and
         ident(grant.owner_ref) and ident(grant.session_ref) and type(grant.scopes) is frozenset and READ in grant.scopes,"unauthorized")
    if write:
        need(WRITE in grant.scopes and grant.explicit_user_submit is True,"unauthorized")
        if type(action) is str and action in DESTRUCTIVE:need(grant.destructive_confirmed is True,"confirmation_required")
    return grant.owner_ref,grant.session_ref

def _title(x,limit):
    need(type(x) is str);s=x.strip()
    need(0<len(s)<=limit and not any(ord(c)<32 or 127<=ord(c)<=159 for c in x))
    return s
def _url(x):
    need(type(x) is str);s=x.strip()
    need(0<len(s)<=2048 and s.lower().startswith("https://") and "\\" not in s and
         not any(c.isspace() or ord(c)<32 or 127<=ord(c)<=159 for c in s))
    try:
        u=urlsplit(s);port=u.port
        need(u.scheme.lower()=="https" and bool(u.hostname) and u.username is None and u.password is None)
        need(not any(k.casefold() in FORBIDDEN_QUERY for k,v in parse_qsl(u.query,keep_blank_values=True,max_num_fields=128)))
    except (ValueError,UnicodeError):raise LearningError("invalid_url") from None
    return s # opaque inert metadata; no resolution, retrieval or URL activation

def _version(x):need(type(x) is int and 0<=x<=2**53-2);return x
def _normalize(action,x):
    need(type(action) is str and action in ACTIONS and type(x) is dict and set(x)==set(ACTIONS[action]))
    p={}
    if "title" in x:p["title"]=_title(x["title"],80 if action.endswith("folder") else 120)
    for name in ("folderId","itemId"):
        if name in x:need(ident(x[name]));p[name]=x[name]
    if "kind" in x:need(x["kind"] in ("course","link") and type(x["kind"]) is str);p["kind"]=x["kind"]
    if "url" in x:p["url"]=_url(x["url"])
    if "expectedVersion" in x:p["expectedVersion"]=_version(x["expectedVersion"])
    return p

def canonical(action,payload):
    return sha256(json.dumps([action,payload],sort_keys=True,separators=(",",":"),ensure_ascii=True).encode()).hexdigest()
def nonce_hash(nonce):
    need(type(nonce) is str and NONCE.fullmatch(nonce) is not None,"invalid_intent")
    return sha256(nonce.encode("ascii")).hexdigest()

SCHEMA="""
CREATE TABLE IF NOT EXISTS learning_folders(
 owner TEXT NOT NULL, id TEXT NOT NULL, title TEXT NOT NULL, normalized_title TEXT NOT NULL,
 version INTEGER NOT NULL DEFAULT 0 CHECK(version>=0), PRIMARY KEY(owner,id), UNIQUE(owner,normalized_title));
CREATE TABLE IF NOT EXISTS learning_items(
 owner TEXT NOT NULL, id TEXT NOT NULL, folder_id TEXT NOT NULL,
 kind TEXT NOT NULL CHECK(kind IN ('course','link')), title TEXT NOT NULL, url TEXT NOT NULL,
 version INTEGER NOT NULL DEFAULT 0 CHECK(version>=0), PRIMARY KEY(owner,id),
 FOREIGN KEY(owner,folder_id) REFERENCES learning_folders(owner,id) ON DELETE RESTRICT);
CREATE TABLE IF NOT EXISTS learning_intents(
 owner TEXT NOT NULL, request_id TEXT NOT NULL, session_ref TEXT NOT NULL,
 action TEXT NOT NULL, digest TEXT NOT NULL, nonce_hash TEXT NOT NULL, expires_at INTEGER NOT NULL,
 PRIMARY KEY(owner,request_id));
CREATE TABLE IF NOT EXISTS learning_receipts(
 owner TEXT NOT NULL, request_id TEXT NOT NULL, session_ref TEXT NOT NULL,
 action TEXT NOT NULL, digest TEXT NOT NULL, nonce_hash TEXT NOT NULL,
 result_json TEXT NOT NULL, PRIMARY KEY(owner,request_id));
"""
def _folder(row):
    return {"id":row["id"],"title":row["title"],"version":row["version"]}
def _item(row):
    return {"id":row["id"],"folderId":row["folder_id"],"kind":row["kind"],"title":row["title"],"url":row["url"],"version":row["version"]}
def _receipt(result):
    # Retain exact action/ID/version idempotency proof, NOT prior URLs or titles
    # (a deletion must not keep a hidden full copy of deleted library metadata).
    if "folder" in result: resource="folder";row=result["folder"]
    elif "item" in result: resource="item";row=result["item"]
    elif "folderId" in result:resource="folder";row={"id":result["folderId"],"version":result["version"]}
    else:resource="item";row={"id":result["itemId"],"version":result["version"]}
    return {"status":result["status"],"resourceType":resource,"resourceId":row["id"],"version":row["version"]}

class LearningStore:
    def __init__(self,path:Path,*,clock=time.time):
        # Explicit trusted config only. Dedicated directory must already exist,
        # service-owned 0700. Never accept a tool-supplied path.
        need(os.geteuid()!=0 and type(path) is type(Path()) and path.is_absolute(),"invalid_storage")
        parent=path.parent
        try:
            d=parent.lstat()
            need(parent.resolve()==parent and stat.S_ISDIR(d.st_mode) and d.st_uid==os.geteuid() and stat.S_IMODE(d.st_mode)==0o700,"invalid_storage")
            try:
                fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600);os.close(fd)
            except FileExistsError:pass
            _private_db(path)
        except OSError:raise LearningError("invalid_storage") from None
        self._path=path;self._clock=clock
        with self._db() as db:db.executescript(SCHEMA)

    def _db(self):
        _private_db(self._path)
        db=sqlite3.connect(self._path,timeout=3)
        db.row_factory=sqlite3.Row;db.execute("PRAGMA foreign_keys=ON");db.execute("PRAGMA secure_delete=ON")
        return _closing_db(db)
    def _time(self):
        n=self._clock();need(type(n) in (int,float) and 0<=n<=2**53-1,"unavailable");return int(n)

    def list(self,grant:VerifiedOwnerContext):
        owner,_=_context(grant)
        try:
            with self._db() as db:
                db.execute("BEGIN")
                folders=db.execute("SELECT id,title,version FROM learning_folders WHERE owner=? ORDER BY normalized_title,id LIMIT ?",(owner,MAX_FOLDERS+1)).fetchall()
                items=db.execute("SELECT id,folder_id,kind,title,url,version FROM learning_items WHERE owner=? ORDER BY folder_id,id LIMIT ?",(owner,MAX_ITEMS+1)).fetchall()
                need(len(folders)<=MAX_FOLDERS and len(items)<=MAX_ITEMS,"unavailable")
                # No cross-owner/outside folder shape is exported even if DB corruption occurs.
                fs=[_folder(r) for r in folders];ids={r["id"] for r in fs}
                data=[_item(r) for r in items];need(all(r["folderId"] in ids for r in data),"unavailable")
                for f in fs:need(ident(f["id"]) and _title(f["title"],80)==f["title"]);_version(f["version"])
                for i in data:need(ident(i["id"]) and i["kind"] in ("course","link") and _title(i["title"],120)==i["title"] and _url(i["url"])==i["url"]);_version(i["version"])
                return {"schemaVersion":1,"status":"ready","observedAt":datetime.fromtimestamp(self._time(),timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "expiresInMs":60000,"folders":fs,"items":data}
        except sqlite3.Error:raise LearningError("unavailable") from None

    def prepare(self,grant:VerifiedOwnerContext,action:str,payload:dict,request_id:str):
        """Prepare exact, short-lived confirmation. No folder/item mutation."""
        owner,session=_context(grant,True,action);p=_normalize(action,payload);need(ident(request_id))
        d=canonical(action,p);now=self._time();nonce=secrets.token_urlsafe(32);hashed=nonce_hash(nonce)
        try:
            with self._db() as db:
                db.execute("BEGIN IMMEDIATE")
                prior=db.execute("SELECT * FROM learning_receipts WHERE owner=? AND request_id=?",(owner,request_id)).fetchone()
                if prior:
                    need((prior["session_ref"],prior["action"],prior["digest"])==(session,action,d),"request_conflict")
                    return {"status":"already_committed","receipt":json.loads(prior["result_json"])}
                current=db.execute("SELECT * FROM learning_intents WHERE owner=? AND request_id=?",(owner,request_id)).fetchone()
                if current:need((current["session_ref"],current["action"],current["digest"])==(session,action,d),"request_conflict")
                db.execute("DELETE FROM learning_intents WHERE owner=? AND expires_at<=?",(owner,now))
                active=db.execute("SELECT count(*) FROM learning_intents WHERE owner=? AND request_id<>?",(owner,request_id)).fetchone()[0]
                need(active<MAX_ACTIVE_INTENTS,"limit")
                # Re-preparing the same uncommitted request retires the old
                # confirmation without ever retaining or exposing its raw token.
                db.execute("INSERT INTO learning_intents VALUES(?,?,?,?,?,?,?) ON CONFLICT(owner,request_id) DO UPDATE SET nonce_hash=excluded.nonce_hash,expires_at=excluded.expires_at",
                           (owner,request_id,session,action,d,hashed,now+INTENT_TTL))
                return {"status":"prepared","action":action,"requestId":request_id,"confirmation":nonce,"expiresInMs":INTENT_TTL*1000,"preview":p}
        except sqlite3.Error:raise LearningError("unavailable") from None

    def commit(self,grant:VerifiedOwnerContext,action:str,payload:dict,request_id:str,confirmation:str):
        """Single-use explicit submit; transactional owner scope/CAS/replay protection."""
        owner,session=_context(grant,True,action);p=_normalize(action,payload);need(ident(request_id))
        d=canonical(action,p);hashed=nonce_hash(confirmation);now=self._time()
        try:
            with self._db() as db:
                db.execute("BEGIN IMMEDIATE")
                prev=db.execute("SELECT * FROM learning_receipts WHERE owner=? AND request_id=?",(owner,request_id)).fetchone()
                if prev:
                    need((prev["session_ref"],prev["action"],prev["digest"])==(session,action,d) and
                         secrets.compare_digest(prev["nonce_hash"],hashed),"request_conflict")
                    return {"status":"already_committed","receipt":json.loads(prev["result_json"])} # exact commit proof, no stale private fields
                intent=db.execute("SELECT * FROM learning_intents WHERE owner=? AND request_id=?",(owner,request_id)).fetchone()
                need(intent is not None and intent["expires_at"]>now and
                     (intent["session_ref"],intent["action"],intent["digest"])==(session,action,d) and
                     secrets.compare_digest(intent["nonce_hash"],hashed),"invalid_intent")
                receipts=db.execute("SELECT count(*) FROM learning_receipts WHERE owner=?",(owner,)).fetchone()[0]
                need(receipts<MAX_RECEIPTS,"limit")
                result=self._mutate(db,owner,action,p)
                db.execute("INSERT INTO learning_receipts VALUES(?,?,?,?,?,?,?)",
                           (owner,request_id,session,action,d,hashed,json.dumps(_receipt(result),separators=(",",":"),ensure_ascii=True)))
                db.execute("DELETE FROM learning_intents WHERE owner=? AND request_id=?",(owner,request_id))
                return result
        except sqlite3.IntegrityError:raise LearningError("conflict") from None
        except sqlite3.Error:raise LearningError("unavailable") from None

    @staticmethod
    def _mutate(db,owner,action,p):
        def folder(id):
            r=db.execute("SELECT * FROM learning_folders WHERE owner=? AND id=?",(owner,id)).fetchone()
            need(r is not None,"not_found");return r
        def item(id):
            r=db.execute("SELECT * FROM learning_items WHERE owner=? AND id=?",(owner,id)).fetchone()
            need(r is not None,"not_found");return r
        if action=="create_folder":
            n=db.execute("SELECT count(*) FROM learning_folders WHERE owner=?",(owner,)).fetchone()[0]
            need(n<MAX_FOLDERS,"limit");id=uuid4().hex
            db.execute("INSERT INTO learning_folders(owner,id,title,normalized_title) VALUES(?,?,?,?)",
                       (owner,id,p["title"],p["title"].casefold()))
            return {"status":"created","folder":_folder(folder(id))}
        if action=="create_item":
            folder(p["folderId"]);n=db.execute("SELECT count(*) FROM learning_items WHERE owner=?",(owner,)).fetchone()[0]
            need(n<MAX_ITEMS,"limit");id=uuid4().hex
            db.execute("INSERT INTO learning_items(owner,id,folder_id,kind,title,url) VALUES(?,?,?,?,?,?)",
                       (owner,id,p["folderId"],p["kind"],p["title"],p["url"]))
            return {"status":"created","item":_item(item(id))}
        if action in ("rename_folder","delete_folder"):
            id=p["folderId"];row=folder(id);need(row["version"]==p["expectedVersion"],"conflict")
            if action=="rename_folder":
                db.execute("UPDATE learning_folders SET title=?,normalized_title=?,version=version+1 WHERE owner=? AND id=? AND version=?",
                           (p["title"],p["title"].casefold(),owner,id,row["version"]))
                return {"status":"updated","folder":_folder(folder(id))}
            need(db.execute("SELECT 1 FROM learning_items WHERE owner=? AND folder_id=? LIMIT 1",(owner,id)).fetchone() is None,"folder_not_empty")
            db.execute("DELETE FROM learning_folders WHERE owner=? AND id=? AND version=?",(owner,id,row["version"]))
            return {"status":"deleted","folderId":id,"version":row["version"]}
        if action in ("update_item","delete_item"):
            id=p["itemId"];row=item(id);need(row["version"]==p["expectedVersion"],"conflict")
            if action=="update_item":
                db.execute("UPDATE learning_items SET title=?,kind=?,url=?,version=version+1 WHERE owner=? AND id=? AND version=?",
                           (p["title"],p["kind"],p["url"],owner,id,row["version"]))
                return {"status":"updated","item":_item(item(id))}
            db.execute("DELETE FROM learning_items WHERE owner=? AND id=? AND version=?",(owner,id,row["version"]))
            return {"status":"deleted","itemId":id,"version":row["version"]}
        raise LearningError("invalid")

class _closing_db:
    def __init__(self,db):self.db=db
    def __enter__(self):return self.db
    def __exit__(self,*exc):
        try:
            if exc[0] is None:self.db.commit()
            else:self.db.rollback()
        finally:self.db.close()

def _private_db(path):
    try:
        parent=path.parent;d=parent.lstat()
        need(parent.resolve()==parent and stat.S_ISDIR(d.st_mode) and d.st_uid==os.geteuid() and stat.S_IMODE(d.st_mode)==0o700,"invalid_storage")
        st=path.lstat();need(stat.S_ISREG(st.st_mode) and st.st_uid==os.geteuid() and stat.S_IMODE(st.st_mode)==0o600 and st.st_nlink==1,"invalid_storage")
    except OSError:raise LearningError("invalid_storage") from None

def configured_learning(path=None,*,trusted_owner_context_available=False):
    """Default-off seam for existing Waypoint process; never a public route."""
    if path is None:return None
    need(trusted_owner_context_available is True,"unauthorized")
    return LearningStore(path)
