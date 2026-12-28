"""Existing-only private Learning reader. No writer, DDL, recovery or provider call.

The independent owner-confirmation writer remains in learning_store. Only the
verified read grant can select owner rows. Mount preflight inspects metadata,
not accounts or stored course/link values. A missing or unsupported database
must stay unavailable; never initialize it from this read lane.
"""
from contextlib import contextmanager
from datetime import datetime,timezone
from pathlib import Path
import os
import re
import sqlite3
import stat
import time
try:
    from .learning_store import (LearningError,READ,SCHEMA,MAX_FOLDERS,MAX_ITEMS,
        _context,_folder,_item,_title,_url,_version,_private_db,ident,need)
except ImportError:
    from learning_store import (LearningError,READ,SCHEMA,MAX_FOLDERS,MAX_ITEMS,
        _context,_folder,_item,_title,_url,_version,_private_db,ident,need)

# Current writer uses the ordinary rollback journal format. A read-only WAL
# connection can create missing -wal/-shm sidecars; do not use immutable=1
# (unsafe with a potential independently authorized writer). Deny those states.
_READ_FLAGS=os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK
_SIDECARS=('-wal','-shm','-journal')
_TABLES={name:' '.join(('CREATE TABLE '+name+columns).split())
         for name,columns in re.findall(r'CREATE TABLE IF NOT EXISTS (learning_\w+)(\(.*?\));',SCHEMA,re.S)}

def _identity(st):
    need(stat.S_ISREG(st.st_mode) and st.st_uid==os.geteuid() and
         stat.S_IMODE(st.st_mode)==0o600 and st.st_nlink==1,'invalid_storage')
    return (st.st_dev,st.st_ino)

def _existing_rollback_identity(path):
    need(os.geteuid()!=0 and type(path) is type(Path()) and path.is_absolute(),'invalid_storage')
    try:
        _private_db(path)
        need(path.resolve(strict=True)==path,'invalid_storage')
        for suffix in _SIDECARS:
            try:path.with_name(path.name+suffix).lstat()
            except FileNotFoundError:continue
            raise LearningError('invalid_storage')
        fd=os.open(path,_READ_FLAGS)
        try:
            identity=_identity(os.fstat(fd))
            header=os.read(fd,100)
            need(len(header)==100 and header[:16]==b'SQLite format 3\x00' and
                 header[18:20]==b'\x01\x01' and identity==_identity(os.fstat(fd)),'invalid_storage')
        finally:os.close(fd)
        need(identity==_identity(path.lstat()),'invalid_storage')
        return identity
    except (OSError,ValueError,RuntimeError):raise LearningError('invalid_storage') from None

def _schema_metadata(db):
    # Exact current typed-store definitions, no view, virtual table, trigger,
    # unknown table or custom index. SQLite's autoindexes are internal. Reject
    # incomplete/unrelated schema rather than "repair" anything.
    rows=db.execute("SELECT type,name,tbl_name,sql FROM sqlite_schema WHERE name NOT GLOB 'sqlite_*'").fetchall()
    need(len(_TABLES)==4 and len(rows)==len(_TABLES),'invalid_storage')
    seen=set()
    for kind,name,table,sql in rows:
        need(kind=='table' and name==table and name in _TABLES and name not in seen and
             type(sql) is str and ' '.join(sql.split())==_TABLES[name],'invalid_storage')
        seen.add(name)

class LearningReadStore:
    """Separate read-only adapter: intentionally has no write methods."""
    def __init__(self,path,*,clock=time.time):
        self._path=path;self._clock=clock;self._file=_existing_rollback_identity(path)
        # Mount verifies existing schema only, never input or owner rows.
        with self._db():pass

    @contextmanager
    def _db(self):
        db=None
        try:
            need(_existing_rollback_identity(self._path)==self._file,'invalid_storage')
            # Path.as_uri percent-escapes the pathname before appending fixed
            # SQLite URI options. mode=ro cannot create a vanished database.
            db=sqlite3.connect(self._path.as_uri()+'?mode=ro',uri=True,timeout=0.25)
            need(_existing_rollback_identity(self._path)==self._file,'invalid_storage')
            # Connection-local defense, not schema or database pragmas.
            db.row_factory=sqlite3.Row
            db.execute('PRAGMA query_only=ON')
            db.execute('PRAGMA trusted_schema=OFF')
            db.execute('BEGIN')
            _schema_metadata(db)
            yield db
            # Detect unexpected replacement before returning the snapshot.
            need(_existing_rollback_identity(self._path)==self._file,'invalid_storage')
        except (sqlite3.Error,OSError,ValueError,RuntimeError):raise LearningError('unavailable') from None
        finally:
            if db is not None:
                try:db.close()
                except sqlite3.Error:raise LearningError('unavailable') from None

    def list(self,grant):
        owner,_=_context(grant)
        need(grant.scopes==frozenset((READ,)),'unauthorized')
        # Same strict bounded projection as LearningStore.list, kept separate
        # from its writable constructor/DB handles and owner-confirmation path.
        with self._db() as db:
            folders=db.execute('SELECT id,title,version FROM learning_folders WHERE owner=? ORDER BY normalized_title,id LIMIT ?',(owner,MAX_FOLDERS+1)).fetchall()
            items=db.execute('SELECT id,folder_id,kind,title,url,version FROM learning_items WHERE owner=? ORDER BY folder_id,id LIMIT ?',(owner,MAX_ITEMS+1)).fetchall()
            need(len(folders)<=MAX_FOLDERS and len(items)<=MAX_ITEMS,'unavailable')
            fs=[_folder(r) for r in folders];ids={r['id'] for r in fs}
            data=[_item(r) for r in items];need(all(r['folderId'] in ids for r in data),'unavailable')
            for f in fs:need(ident(f['id']) and _title(f['title'],80)==f['title']);_version(f['version'])
            for i in data:need(ident(i['id']) and i['kind'] in ('course','link') and _title(i['title'],120)==i['title'] and _url(i['url'])==i['url']);_version(i['version'])
            now=self._clock();need(type(now) in (int,float) and 0<=now<=2**53-1,'unavailable')
            return {'schemaVersion':1,'status':'ready','observedAt':datetime.fromtimestamp(int(now),timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
                    'expiresInMs':60000,'folders':fs,'items':data}

class LearningReadBinding:
    def __init__(self,store,verified_context_supplier):
        self._store=store;self._context=verified_context_supplier
    def list(self):
        try:return self._store.list(self._context())
        except LearningError as e:return {'schemaVersion':1,'status':'unavailable','reason':e.code}
        except Exception:return {'schemaVersion':1,'status':'unavailable'}

def bind_learning_readonly(path=None,*,verified_context_supplier=None):
    if path is None:return None
    need(callable(verified_context_supplier),'unauthorized')
    return LearningReadBinding(LearningReadStore(path),verified_context_supplier)


def optional_learning_readonly(path=None,*,verified_context_supplier=None):
    """Only the optional mount failure is swallowed; keep the other core routes."""
    try:return bind_learning_readonly(path,verified_context_supplier=verified_context_supplier)
    except LearningError:return None
