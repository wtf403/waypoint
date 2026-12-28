"""Private Learning read-only mount selection; no account grant or DB creation.

Default OFF. The operator must separately review/provision the exact root-managed
policy and existing service-owned database, then separately authorize the app
read grant through the unchanged issuer. Never use the app-token directory or
caller/environment values as configuration.
"""
import json
import os
import stat
from pathlib import Path

DB_PATH=Path('/var/lib/waypoint-learning/learning.sqlite')
POLICY_LIMIT=512
_DIR_FLAGS=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
_FILE_FLAGS=os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK

class LearningStartupError(RuntimeError):
    def __init__(self):super().__init__('Learning startup unavailable')

def _need(ok):
    if not ok:raise LearningStartupError()

def _unique_pairs(pairs):
    result={}
    for key,value in pairs:
        _need(key not in result);result[key]=value
    return result

def _parse_policy(raw):
    _need(type(raw) is bytes and 0<len(raw)<=POLICY_LIMIT)
    try:
        doc=json.loads(raw.decode('utf-8'),object_pairs_hook=_unique_pairs)
    except (ValueError,UnicodeError):raise LearningStartupError() from None
    _need(type(doc) is dict and set(doc)=={'schemaVersion','mode','storagePath'} and
          type(doc['schemaVersion']) is int and doc['schemaVersion']==1 and
          doc['mode']=='read-only-v1' and doc['storagePath']==str(DB_PATH))
    return DB_PATH

def _policy_dir_ok(st,gid):
    return stat.S_ISDIR(st.st_mode) and st.st_uid==0 and st.st_gid==gid and stat.S_IMODE(st.st_mode)==0o750

def _policy_file_ok(st,gid):
    return stat.S_ISREG(st.st_mode) and st.st_uid==0 and st.st_gid==gid and st.st_nlink==1 and stat.S_IMODE(st.st_mode)==0o640 and 0<st.st_size<=POLICY_LIMIT

def _read_policy():
    # Fixed Linux descriptor walk; app-only systemd credentials stay untouched.
    _need(os.geteuid()!=0)
    gid=os.getegid()
    etc=os.open('/etc',_DIR_FLAGS)
    try:
        st=os.fstat(etc);_need(stat.S_ISDIR(st.st_mode) and st.st_uid==st.st_gid==0 and not st.st_mode&0o022)
        try:directory=os.open('waypoint-learning',_DIR_FLAGS,dir_fd=etc)
        except FileNotFoundError:return None
        try:
            _need(_policy_dir_ok(os.fstat(directory),gid))
            try:fd=os.open('read-only.json',_FILE_FLAGS,dir_fd=directory)
            except FileNotFoundError:return None
            try:
                before=os.fstat(fd);_need(_policy_file_ok(before,gid))
                data=os.read(fd,POLICY_LIMIT+1)
                after=os.fstat(fd)
                _need(_policy_file_ok(after,gid) and len(data)==before.st_size==after.st_size and
                      (before.st_dev,before.st_ino,before.st_mtime_ns,before.st_ctime_ns)==
                      (after.st_dev,after.st_ino,after.st_mtime_ns,after.st_ctime_ns))
                return data
            finally:os.close(fd)
        finally:os.close(directory)
    finally:os.close(etc)

def _validate_storage(path):
    # Provision an initialized private store deliberately before activation.
    # This metadata check creates nothing; the separate runtime read-only
    # adapter rejects an empty/unsupported schema rather than initializing it.
    uid=os.geteuid();_need(uid!=0)
    _need(type(path) is type(Path()) and path.is_absolute())
    try:canonical=path.resolve(strict=True)
    except (OSError,RuntimeError):raise LearningStartupError() from None
    _need(canonical==path)
    parent=path.parent.lstat();st=path.lstat()
    _need(stat.S_ISDIR(parent.st_mode) and parent.st_uid==uid and stat.S_IMODE(parent.st_mode)==0o700)
    _need(stat.S_ISREG(st.st_mode) and st.st_uid==uid and st.st_nlink==1 and stat.S_IMODE(st.st_mode)==0o600)
    return True

def configured_learning_path(*,read_policy=_read_policy,validate_storage=_validate_storage):
    """Return only the exact trusted path or None; invalid policy raises generic error.

    Injected callables exist only for isolated fixture tests; production invokes
    this function with no arguments. Neither callable creates storage or grants.
    """
    try:
        raw=read_policy()
        if raw is None:return None
        path=_parse_policy(raw)
        _need(validate_storage(path) is True)
        return path
    except LearningStartupError:raise
    except (OSError,ValueError,TypeError,UnicodeError):raise LearningStartupError() from None
