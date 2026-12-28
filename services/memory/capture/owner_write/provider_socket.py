"""Separate one-shot authenticated write receiver; no automatic start.

Uses only prior generic finite AF_UNIX peer/path/frame helpers. Separate
path, key, audience and scope; no recent/general receiver or broad API.
"""
from pathlib import Path
import socket,os,threading,stat
from ...transport.protocol import require,valid_key
from ...transport.provider_socket import SocketPolicy,_dir,_peer,_recv_one,_identity,_valid_policy
from ..ingestion import VerifiedWriteRequest,WriteConsent,SCOPE,PROCESSING
from ..provider_binding import compose_capture,CaptureBindingPolicy,processing_binding_ref
from ...recent.provider_recent import utc_now
from .protocol import request,response,frame,open_frame,REQUEST_MAX,UNAVAILABLE,UNCERTAIN

PATH="/run/mem0-capture"
NAME="write.sock"

class DisabledWriteSocket:
    enabled=False
    def start(self):return False
    def close(self):return True

class WriteSocket:
    enabled=True
    def __init__(self,policy,binding_policy,gateway,memory,ledger,key,verify_processing,clock=utc_now,
                 fixture_directory=None):
        # Only explicit source-level fixture directory support; production
        # activation must omit it and use exact fixed separate path.
        expected=PATH if fixture_directory is None else fixture_directory
        require(_valid_policy(policy) and policy.directory==expected and policy.peer_uid!=policy.provider_uid
           and policy.bridge_gid not in (policy.peer_gid,os.getegid())
           and type(binding_policy) is CaptureBindingPolicy and valid_key(key) and hasattr(socket,"SO_PEERCRED"))
        self.policy=policy;self.binding_policy=binding_policy;self.key=key;self.clock=clock
        self.closed=threading.Event();self.active=None;self.listener=None;self.thread=None;self.identity=None
        self.seen={}
        def resolve(proof):
            # Only the current bounded verified one-shot in this receiver
            # thread, not a caller-controlled current consent boolean.
            if self.closed.is_set() or self.active is None:return None
            current,grant=self.active
            return grant if current==proof and self.clock()<proof.expires_at else None
        self.binding=compose_capture(approved=True,policy=binding_policy,gateway=gateway,memory=memory,
          ledger=ledger,resolve_current=resolve,verify_processing=verify_processing,clock=clock)
        require(self.binding.available is True)
    def _save(self,req,draft):
        p=req["payload"];now=self.clock()
        require(p["accountRef"]==self.binding_policy.account_ref and p["bindingRef"]==self.binding_policy.store_ref)
        # In-process bounded nonce fence; exact persistent receipt ledger
        # prevents duplicate add after restart within proof lifetime.
        self.seen={k:v for k,v in self.seen.items() if v>now}
        if req["nonce"] in self.seen or len(self.seen)>=256:return dict(UNCERTAIN)
        self.seen[req["nonce"]]=req["expiresAt"]
        proof=VerifiedWriteRequest(p["accountRef"],p["sessionRef"],p["consentRef"],req["nonce"],draft.digest,
             SCOPE,req["issuedAt"],req["expiresAt"],True)
        grant=WriteConsent(p["accountRef"],p["sessionRef"],p["consentRef"],req["nonce"],draft.digest,
             self.binding_policy.mem0_owner,SCOPE,PROCESSING,processing_binding_ref(self.binding_policy),True,
             p["decisionAt"],req["expiresAt"])
        self.active=(proof,grant)
        try:return self.binding.capture(draft,proof)
        finally:self.active=None
    def _serve(self):
        while not self.closed.is_set():
            try:conn,_=self.listener.accept()
            except TimeoutError:continue
            except OSError:break
            with conn:
                try:
                    if self.closed.is_set() or not _peer(conn,self.policy):continue
                    req,draft=request(open_frame(_recv_one(conn,limit=REQUEST_MAX),"request",self.key),self.clock())
                    if self.closed.is_set():continue
                    value=self._save(req,draft)
                    if not self.closed.is_set() and self.clock()<req["expiresAt"]:
                        conn.settimeout(2.0);conn.sendall(frame(response(value,req,self.clock()),"response",self.key))
                except Exception:
                    # No raw data/log/provider exception, retry or guess.
                    pass
    def start(self):
        if self.closed.is_set() or self.listener is not None:return False
        try:
            parent=_dir(self.policy);path=os.path.join(self.policy.directory,NAME)
            require(not os.path.lexists(path))
            self.listener=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
            self.listener.bind(path);st=os.lstat(path);self.identity=_identity(st)
            require(stat.S_ISSOCK(st.st_mode) and st.st_uid==self.policy.provider_uid and st.st_gid==self.policy.bridge_gid and st.st_nlink==1)
            os.chmod(path,0o660,follow_symlinks=False);st=os.lstat(path)
            require(_identity(st)==self.identity and stat.S_IMODE(st.st_mode)==0o660 and _dir(self.policy)==parent)
            self.listener.listen(1);self.listener.settimeout(.2)
            self.thread=threading.Thread(target=self._serve,daemon=True,name="mem0-explicit-write")
            self.thread.start();return True
        except Exception:self.close();return False
    def close(self):
        self.closed.set()
        if self.listener is not None:
            try:self.listener.close()
            except OSError:pass
        if self.thread is not None and self.thread.ident is not None:
            self.thread.join(7.0)
            if self.thread.is_alive():return False
        if self.identity is not None:
            path=os.path.join(self.policy.directory,NAME)
            try:
                st=os.lstat(path)
                if stat.S_ISSOCK(st.st_mode) and _identity(st)==self.identity:os.unlink(path)
            except OSError:pass
        self.key=None;self.active=None;self.seen.clear();self.listener=None;self.identity=None
        return True

def create_write_socket(*,approved=False,policy=None,binding_policy=None,gateway=None,
                       memory=None,ledger=None,key=None,verify_processing=None,clock=utc_now):
    if approved is not True:return DisabledWriteSocket()
    try:return WriteSocket(policy,binding_policy,gateway,memory,ledger,key,verify_processing,clock)
    except Exception:return DisabledWriteSocket()
