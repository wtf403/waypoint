"""Source-only staging receiver. Bounded one artifact, no authority to activate."""
import os
import stat
import time
import sys
import signal
import zipfile
from pathlib import Path
from plugin_release import (require,canonical,parse,sha,read_regular,validate_archive,validate_intent,MAX_ARCHIVE)

PIN=Path('/etc/waypoint-plugin-stage/approved.json')
INCOMING=Path('/var/lib/waypoint-plugin-stage/incoming')
COMMAND='stage-app-only-v1'
# This script is not installed, and no deploy identity is created by this repo.

def approved_pin(raw,now):
    doc=parse(raw)
    require(type(doc) is dict and set(doc)=={'intent','approvedAt','expiresAt','ownerStageApprovalRef'},'exact approved pin required')
    intent=validate_intent(doc['intent'])
    require(type(doc['approvedAt']) is int and type(doc['expiresAt']) is int and
            doc['approvedAt']<=now<doc['expiresAt']<=doc['approvedAt']+900,'stage approval expired')
    import re
    ref=doc['ownerStageApprovalRef']
    require(type(ref) is str and re.fullmatch(r'[A-Za-z0-9_.:~-]{8,256}',ref) is not None,'owner stage reference required')
    return intent

def protected_pin(path):
    require(path.resolve()==path and path.is_file(),'invalid staging pin')
    for parent in (path.parent,*path.parent.parents):
        st=parent.lstat();require(stat.S_ISDIR(st.st_mode) and st.st_uid==0 and not st.st_mode&0o022,'unprotected pin ancestor')
    st=path.lstat();require(stat.S_ISREG(st.st_mode) and st.st_uid==0 and st.st_nlink==1 and not st.st_mode&0o022,'unprotected staging pin')
    return read_regular(path,8192)

def secure_incoming(path,uid):
    require(path.resolve()==path,'invalid stage root')
    st=path.lstat();require(stat.S_ISDIR(st.st_mode) and st.st_uid==uid and stat.S_IMODE(st.st_mode)==0o700,'wrong staging identity/directory')
    for parent in path.parents:
        st=parent.lstat();require(stat.S_ISDIR(st.st_mode) and st.st_uid==0 and not st.st_mode&0o022,'unprotected staging ancestor')

def stage(raw,pin_raw,incoming,*,now=None,icon_sha=None,confirm=None):
    # Callable only as a source-only fixture or through the fixed CLI below.
    now=int(time.time()) if now is None else now
    intent=approved_pin(pin_raw,now)
    validate_archive(raw,intent,icon_sha) if icon_sha is not None else validate_archive(raw,intent)
    if confirm is not None:confirm()
    # Unique immutable-by-contract transaction directory. Stage account has no
    # access to root operator, service config or runtime DBs. No clobber/retry.
    name='stage-'+intent['version']+'-'+intent['packageSha256']
    result=incoming/name
    result.mkdir(mode=0o700,exist_ok=False)
    def write(name,value):
        path=result/name
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'wb') as f:f.write(value);f.flush();os.fsync(f.fileno())
        require(read_regular(path,MAX_ARCHIVE)==value,'stage readback failed')
    write(intent['packageFilename'],raw)
    write('DEPLOYMENT-INTENT.json',canonical(intent))
    receipt=dict(schemaVersion=1,status='staged-not-activated',intentSha256=sha(canonical(intent)),
                 packageSha256=intent['packageSha256'],sourceCommit=intent['sourceCommit'],
                 repositoryId=intent['repositoryId'],stagePinSha256=sha(pin_raw),stagedAt=now)
    write('STAGED-RECEIPT.json',canonical(receipt))
    for path in (result,incoming):
        fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:os.fsync(fd)
        finally:os.close(fd)
    return receipt

def main():
    require(os.geteuid()!=0 and os.environ.get('SSH_ORIGINAL_COMMAND')==COMMAND and len(sys.argv)==1,'fixed stage command required')
    secure_incoming(INCOMING,os.geteuid())
    pin_raw=protected_pin(PIN);approved_pin(pin_raw,int(time.time()))
    # Deadline covers stream receive; no unbounded SSH stdin or command input.
    def timeout(*_):raise ValueError('staging deadline')
    signal.signal(signal.SIGALRM,timeout);signal.alarm(30)
    raw=sys.stdin.buffer.read(MAX_ARCHIVE+1)
    def confirm():
        require(protected_pin(PIN)==pin_raw,'stage pin changed')
        approved_pin(pin_raw,int(time.time()));secure_incoming(INCOMING,os.geteuid())
    receipt=stage(raw,pin_raw,INCOMING,confirm=confirm)
    signal.alarm(0)
    print(canonical(receipt).decode().strip())
if __name__=='__main__':
    try:main()
    except (OSError,ValueError,RuntimeError,zipfile.BadZipFile):print('Stage refused; no activation performed',file=sys.stderr);raise SystemExit(1) from None
