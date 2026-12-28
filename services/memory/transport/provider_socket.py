"""Dedicated two-channel AF_UNIX transport for the existing Mem0 provider.

Not mounted or started by import. No general socket path, key loading, storage
path, database open, network client, OAuth scope or owner discovery.
"""
from dataclasses import dataclass
from pathlib import Path
import os,socket,stat,struct,threading,time,hmac
from .protocol import (CHANNELS,REQUEST_MAX,valid_key,open_frame,make_frame,valid_request,response,require)
from ..activation.provider_binding import ProviderBindingPolicy,compose_recent
from ..activation.consent_lease import ProviderConsentLease,VerifiedControl
from ..recent.provider_recent import VerifiedRecentRequest,utc_now

NAMES={"control":"recent-control.sock","read":"recent-read.sock"}
PATH="/run/mem0-recent"
UNAVAILABLE={"status":"unavailable"}

@dataclass(frozen=True)
class SocketPolicy:
    # Fixed operator-configured directory/identity; not request-controlled.
    directory: str
    provider_uid: int
    bridge_gid: int
    peer_uid: int
    peer_gid: int

def _identity(st):return (st.st_dev,st.st_ino)
def _valid_policy(p):
    return (type(p) is SocketPolicy and type(p.directory) is str and Path(p.directory).is_absolute()
      and str(Path(p.directory))==p.directory and all(type(v) is int and v>0 for v in (
      p.provider_uid,p.bridge_gid,p.peer_uid,p.peer_gid)) and p.provider_uid==os.geteuid())
def _dir(p):
    require(_valid_policy(p) and os.path.realpath(p.directory)==p.directory)
    st=os.lstat(p.directory)
    require(stat.S_ISDIR(st.st_mode) and st.st_uid==p.provider_uid and st.st_gid==p.bridge_gid
       and stat.S_IMODE(st.st_mode)==0o2750)
    return _identity(st)
def _peer(conn,p):
    # Linux kernel SO_PEERCRED, exactly the peer UID+primary effective GID.
    # No platform fallback, proxy headers, requester password or trust bool.
    try:
        raw=conn.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,struct.calcsize("3i"))
        pid,uid,gid=struct.unpack("3i",raw)
        return pid>0 and uid==p.peer_uid and gid==p.peer_gid
    except Exception:return False

def _recv_one(conn,limit=REQUEST_MAX,timeout=2.0):
    # Exactly one frame plus orderly EOF. Client half-closes after its request.
    deadline=time.monotonic()+timeout;parts=[];size=0;expected=None
    while True:
        remaining=deadline-time.monotonic()
        require(remaining>0);conn.settimeout(remaining)
        chunk=conn.recv(min(4096,4+limit+1-size))
        if not chunk:break
        parts.append(chunk);size+=len(chunk)
        require(size<=4+limit)
        if expected is None and size>=4:
            expected=struct.unpack("!I",b"".join(parts)[:4])[0]+4
            require(4<expected<=4+limit)
        if expected is not None:require(size<=expected)
    require(expected is not None and size==expected)
    return b"".join(parts)

class DisabledRecentSockets:
    enabled=False
    def start(self):return False
    def close(self):return True

class RecentSockets:
    enabled=True
    def __init__(self,socket_policy,binding_policy,gateway,memory,control_key,read_key,clock=utc_now):
        require(_valid_policy(socket_policy) and type(binding_policy) is ProviderBindingPolicy
          and valid_key(control_key) and valid_key(read_key) and not hmac.compare_digest(control_key,read_key)
          and callable(clock) and hasattr(socket,"SO_PEERCRED"))
        self.policy=socket_policy;self.binding_policy=binding_policy;self._clock=clock
        self._keys={"control":control_key,"read":read_key};self._listeners={};self._threads={}
        self._identities={};self._closed=threading.Event();self._control=object();self._read=object()
        self._lease=ProviderConsentLease(binding_policy,approved=True,control_authority=self._control,
                         read_authority=self._read,clock=clock)
        self._binding=compose_recent(approved=True,policy=binding_policy,gateway=gateway,
             memory=memory,resolve_current=self._lease.resolve_current,clock=clock)
        # compose_recent can fail closed. Do not open listeners if mismatch.
        from ..activation.provider_binding import DisabledRecentBinding
        require(not isinstance(self._binding,DisabledRecentBinding))
    def _process(self,channel,req):
        v=req["payload"];now=self._clock()
        require(v["accountRef"]==self.binding_policy.account_ref and v["bindingRef"]==self.binding_policy.store_ref)
        if channel=="control":
            decision=VerifiedControl(req["action"],v["accountRef"],v["sessionRef"],v["consentRef"],
               v["bindingRef"],v["scope"],v["windowDays"],v["decisionAt"],v["grantExpiresAt"],
               req["nonce"],req["issuedAt"],req["expiresAt"])
            return self._lease.control(self._control,decision)
        proof=VerifiedRecentRequest(v["accountRef"],v["sessionRef"],v["consentRef"],v["scope"],
                      req["issuedAt"],req["expiresAt"])
        if not self._lease.admit_read(self._read,req["nonce"],proof):return (None,dict(UNAVAILABLE))
        try:return (proof,self._binding.recent(proof))
        except Exception:
            self._lease.finish_read(self._read,proof)
            return (None,dict(UNAVAILABLE))
    def _serve(self,channel):
        listener=self._listeners[channel];key=self._keys[channel]
        while not self._closed.is_set():
            try:conn,_=listener.accept()
            except TimeoutError:continue
            except OSError:break
            with conn:
                proof=None
                try:
                    if self._closed.is_set() or not _peer(conn,self.policy):continue
                    frame=_recv_one(conn);req=valid_request(open_frame(frame,channel,"request",key),channel,self._clock())
                    if self._closed.is_set():continue
                    result=self._process(channel,req)
                    if channel=="read":proof,result=result
                    def deliver(value):
                        if self._closed.is_set() or self._clock()>=req["expiresAt"]:return
                        body=make_frame(response(value,channel,req["nonce"],self._clock()),channel,"response",key)
                        conn.settimeout(2.0);conn.sendall(body)
                    if channel=="read" and proof is not None:
                        # Linearize final bounded transport send against the
                        # same short provider lease lock. Control may revoke
                        # throughout the metadata/point reads; if revoke wins
                        # this final lock first, only unavailable is sent.
                        # A control ACK can never overtake a successful send.
                        with self._lease._lock:
                            deliver(result if self._lease.resolve_current(proof) is not None else dict(UNAVAILABLE))
                    else:deliver(result)
                except Exception:
                    # Bad peer/proof/framing/response -> close, never log raw data
                    # or emit provider error/IDs. No retry.
                    pass
                finally:
                    if proof is not None:self._lease.finish_read(self._read,proof)
    def start(self):
        # Explicit activation by trusted composition only. Caller must ensure
        # provider's normal lifecycle is already initialized. Never replace a
        # pre-existing socket, and only clean the exact inode this object bound.
        if self._closed.is_set() or self._listeners:return False
        try:
            directory_identity=_dir(self.policy)
            for name in CHANNELS:
                require(_dir(self.policy)==directory_identity)
                path=os.path.join(self.policy.directory,NAMES[name])
                require(not os.path.lexists(path))
                listener=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
                self._listeners[name]=listener
                listener.bind(path)
                st=os.lstat(path);self._identities[name]=_identity(st)
                require(stat.S_ISSOCK(st.st_mode) and st.st_uid==self.policy.provider_uid
                    and st.st_gid==self.policy.bridge_gid and st.st_nlink==1)
                os.chmod(path,0o660,follow_symlinks=False)
                st=os.lstat(path)
                require(_identity(st)==self._identities[name] and stat.S_IMODE(st.st_mode)==0o660 and
                    _dir(self.policy)==directory_identity)
                listener.listen(2);listener.settimeout(.2)
            for name in CHANNELS:
                thread=threading.Thread(target=self._serve,args=(name,),daemon=True,
                                            name="mem0-recent-"+name)
                self._threads[name]=thread;thread.start()
            return True
        except Exception:
            self.close();return False
    def close(self):
        self._closed.set();self._lease.close()
        for listener in self._listeners.values():
            try:listener.close()
            except OSError:pass
        for t in self._threads.values():
            if t.ident is not None:t.join(7.0)
        if any(t.is_alive() for t in self._threads.values()):
            # Caller must NOT close the shared Memory object while a read
            # remains in flight; process manager owns eventual shutdown.
            return False
        for name,identity in self._identities.items():
            path=os.path.join(self.policy.directory,NAMES[name])
            try:
                st=os.lstat(path)
                if stat.S_ISSOCK(st.st_mode) and _identity(st)==identity:os.unlink(path)
            except OSError:pass
        self._listeners.clear();self._threads.clear();self._identities.clear();self._keys.clear()
        return True

def create_recent_sockets(*,approved=False,socket_policy=None,binding_policy=None,gateway=None,
      memory=None,control_key=None,read_key=None,clock=utc_now):
    if approved is not True:return DisabledRecentSockets()
    try:return RecentSockets(socket_policy,binding_policy,gateway,memory,control_key,read_key,clock)
    except Exception:return DisabledRecentSockets()
