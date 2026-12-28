"""Optional Mem0 recent-only provider activation. Default off.

Trusted service manager supplies protected exact owner mapping, current
authenticated bridge UID/GID, dedicated runtime directory/group and two
independent raw keys. Never accepts environment/HTTP supplied data paths or
queries. No side effects on import. Existing general provider stays intact.
"""
from dataclasses import dataclass
import grp, json, os, pathlib, re, stat, subprocess
from waypoint_recent.activation.provider_binding import ProviderBindingPolicy
from waypoint_recent.transport.provider_socket import (
    SocketPolicy,create_recent_sockets,DisabledRecentSockets,PATH
)
from waypoint_recent.recent.provider_recent import SCOPE,OPAQUE

ENABLE="MEM0_RECENT_ENABLED"
CREDENTIALS="/run/credentials/mem0-private.service"
POLICY="mem0-recent-policy.json"
CONTROL="MEM0_RECENT_CONTROL_KEY"
READ="MEM0_RECENT_READ_KEY"
BRIDGE_GROUP="mem0-recent-bridge"
AUTH_UNIT="waypoint-auth.service"
FIELDS={"schemaVersion","mode","scope","dedicatedBindingApproved","accountRef","mem0Owner","storeRef","bridgeGid","peerUid","peerGid"}
LIMITS={POLICY:2048,CONTROL:32,READ:32}

class ActivationUnavailable(ValueError):pass
def require(x):
    if not x:raise ActivationUnavailable("recent provider unavailable")
def _pairs(pairs):
    value={}
    for k,v in pairs:
        require(k not in value);value[k]=v
    return value
def _bad(_):raise ActivationUnavailable("invalid protected policy")
def valid_policy(raw):
    try:
        require(type(raw) is bytes and 0<len(raw)<=LIMITS[POLICY])
        p=json.loads(raw.decode("utf-8","strict"),object_pairs_hook=_pairs,parse_constant=_bad)
        require(type(p) is dict and set(p)==FIELDS and type(p["schemaVersion"]) is int and p["schemaVersion"]==1
         and p["mode"]=="owner-recent-readonly-v1" and p["scope"]==SCOPE
         and p["dedicatedBindingApproved"] is True
         and all(type(p[k]) is str and OPAQUE.fullmatch(p[k]) for k in ("accountRef","storeRef"))
         and type(p["mem0Owner"]) is str and re.fullmatch(r"[A-Za-z0-9_-]{1,64}",p["mem0Owner"])
         and all(type(p[k]) is int and 0<p[k]<2**31 for k in ("bridgeGid","peerUid","peerGid")))
        return p
    except Exception:raise ActivationUnavailable("invalid protected policy") from None

def read_protected(name):
    # The existing provider's principals loader requires root:root 0440.
    # Separate dedicated file names only, fixed service-manager namespace.
    require(name in LIMITS and os.environ.get("CREDENTIALS_DIRECTORY")==CREDENTIALS)
    directory=pathlib.Path(CREDENTIALS)
    require(directory.resolve(strict=True)==directory and directory.is_dir())
    path=directory/name
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        s=os.fstat(f.fileno())
        require(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_uid==0 and s.st_gid==0
            and stat.S_IMODE(s.st_mode)==0o440 and 0<s.st_size<=LIMITS[name])
        value=f.read(LIMITS[name]+1)
        require(len(value)==s.st_size)
        return value

def current_auth_peer():
    # Fixed service-manager metadata and exact current process UID/GID only.
    # No environment, cmdline, identity records, tokens or application data.
    props=("Id","LoadState","ActiveState","SubState","User","Group","DynamicUser","MainPID")
    r=subprocess.run(["systemctl","show",AUTH_UNIT,*(f"--property={p}" for p in props)],
                 capture_output=True,text=True,check=True,timeout=3)
    pairs=[line.split("=",1) for line in r.stdout.splitlines()]
    require(len(pairs)==len(props) and all(len(x)==2 for x in pairs))
    values=dict(pairs)
    require(set(values)==set(props) and all(values.get(k)==v for k,v in
      {"Id":AUTH_UNIT,"LoadState":"loaded","ActiveState":"active","SubState":"running",
       "User":"waypoint-auth","Group":"waypoint-auth","DynamicUser":"yes"}.items()))
    pid=int(values["MainPID"]);require(pid>1)
    # Only status metadata. Verify the service still has the same main PID
    # after reading, and all numeric process identities are consistent.
    with open(f"/proc/{pid}/status","rb") as f:
        raw=f.read(32769);require(len(raw)<=32768)
    rows={line.split(b":",1)[0]:line.split(b":",1)[1].split() for line in raw.splitlines()
         if line.startswith((b"Uid:",b"Gid:"))}
    require(set(rows)=={b"Uid",b"Gid"} and all(len(rows[k])==4 for k in rows))
    uids=[int(v) for v in rows[b"Uid"]];gids=[int(v) for v in rows[b"Gid"]]
    require(len(set(uids))==len(set(gids))==1 and uids[0]>0 and gids[0]>0)
    check=subprocess.run(["systemctl","show",AUTH_UNIT,"--property=MainPID","--value"],
           capture_output=True,text=True,check=True,timeout=3)
    require(check.stdout.strip()==str(pid))
    return uids[0],gids[0]

def group_id():
    return grp.getgrnam(BRIDGE_GROUP).gr_gid

def prepare_recent(memory,gateway,*,environ=os.environ,read=read_protected,
                   peer=current_auth_peer,bridge_group=group_id,create=create_recent_sockets):
    # Existing service has no activation flag, no credentials or directory.
    # Inert absent/false; perform ZERO key/policy/identity/group/Memory access.
    if environ.get(ENABLE)!="1":return DisabledRecentSockets()
    try:
        p=valid_policy(read(POLICY))
        # Resolve *exact* bound existing auth identity and dedicated group, not
        # general mem0-client or arbitrary runtime/app user. Future auth UID
        # drift requires deliberate rebind/restart; never silently widen.
        require(peer()==(p["peerUid"],p["peerGid"]) and bridge_group()==p["bridgeGid"])
        require(os.getuid()==os.geteuid() and os.geteuid()>0 and os.getgid()>0
            and p["peerUid"]!=os.geteuid() and p["peerGid"]!=os.getgid()
            and p["bridgeGid"] not in (os.getgid(),p["peerGid"]))
        # Current Gateway already loaded its authorized owner mapping via
        # existing service startup. Check membership without enumerating or
        # exposing any owners. No actual Memory queries.
        require(p["mem0Owner"] in gateway._owners)
        control=read(CONTROL);read_key=read(READ)
        require(type(control) is bytes and type(read_key) is bytes and len(control)==len(read_key)==32 and control!=read_key)
        return create(approved=True,socket_policy=SocketPolicy(PATH,os.geteuid(),p["bridgeGid"],p["peerUid"],p["peerGid"]),
            binding_policy=ProviderBindingPolicy(p["accountRef"],p["mem0Owner"],p["storeRef"],SCOPE),
            gateway=gateway,memory=memory,control_key=control,read_key=read_key)
    except Exception:return DisabledRecentSockets()

def start_recent(memory,gateway):
    recent=prepare_recent(memory,gateway)
    if not recent.enabled:return recent
    if recent.start():return recent
    recent.close();return DisabledRecentSockets()
