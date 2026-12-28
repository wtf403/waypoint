"""Dedicated UNIX socket-activated Cal.com helper, no TCP/public direct bind."""
import os,stat,sys,socket,struct,selectors,pwd,time
from pathlib import Path
from urllib.parse import urlsplit,parse_qsl
from standalone import Configuration,EncryptedVault,CalService,canonical,require,Unavailable,token
from composition import strict_load,DISCONNECTED

CALLBACK_PATH="/calcom/oauth/callback"
RESULT_URL="https://waypoint.403.wtf/calcom/oauth/result"
CRED_DIR=Path("/run/credentials/waypoint-calcom.service")
STATE_DIR=Path("/var/lib/waypoint-calcom")
MAX_INPUT=8192
def cred(name,limit):
    require(os.environ.get("CREDENTIALS_DIRECTORY")==str(CRED_DIR) and name in ("client-config","vault-key","board-auth-key","calcom-client-id","calcom-client-secret"))
    p=CRED_DIR/name
    require(p.resolve()==p)
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        s=os.fstat(f.fileno());require(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_uid==os.geteuid() and
             stat.S_IMODE(s.st_mode) in (0o400,0o600) and 0<s.st_size<=limit)
        raw=f.read(limit+1);require(len(raw)==s.st_size);return raw
def parse_callback(raw):
    require(type(raw)is bytes and 0<len(raw)<=MAX_INPUT and raw.endswith(b"\r\n\r\n"))
    lines=raw[:-4].decode("ascii").split("\r\n")
    method,target,version=lines[0].split(" ")
    require(method=="GET" and version in ("HTTP/1.0","HTTP/1.1"))
    headers={}
    for line in lines[1:]:
        k,sep,v=line.partition(":");k=k.lower()
        require(bool(sep) and k and k not in headers);headers[k]=v.strip()
    require(headers.get("host")=="waypoint.403.wtf" and headers.get("content-length","0")=="0" and "transfer-encoding" not in headers)
    url=urlsplit(target)
    require(not url.scheme and not url.netloc and not url.fragment and url.path==CALLBACK_PATH)
    fields={}
    for k,v in parse_qsl(url.query,strict_parsing=True,max_num_fields=3):
        require(k not in fields and 0<len(v)<=4096);fields[k]=v
    require(set(fields) in ({"state","code"},{"state","error"},{"state","error","error_description"}))
    return {"state":fields["state"],"code":fields.get("code"),"denied":"error" in fields}
def callback_response():
    # Byte-identical outcome for success, provider refusal/error, malformed
    # callback and replay. Never retain the one-use code/state in the address
    # bar of a result page or reflect a provider error. Status remains private
    # in the root-local control protocol, not a browser query or cookie.
    return (b"HTTP/1.0 303 See Other\r\nLocation: "+RESULT_URL.encode("ascii")+
            b"\r\nCache-Control: no-store\r\nReferrer-Policy: no-referrer\r\n"
            b"Content-Security-Policy: default-src 'none'\r\nX-Content-Type-Options: nosniff\r\n"
            b"Connection: close\r\nContent-Length: 0\r\n\r\n")
def control(svc,doc):
    require(type(doc)is dict)
    action=doc.get("action")
    if action=="status":
        require(set(doc)=={"action"});return svc.status()
    if action=="begin":
        require(set(doc)=={"action","ownerApprovalRef","timeZone"})
        return {"authorizationURL":svc.begin(doc["ownerApprovalRef"],doc["timeZone"])}
    if action=="account":
        require(set(doc)=={"action","ownerApprovalRef"});return svc.account(doc["ownerApprovalRef"])
    if action=="inventory":
        require(set(doc)=={"action","ownerApprovalRef","confirmedAccountId"});return svc.inventory(doc["ownerApprovalRef"],doc["confirmedAccountId"])
    if action=="select":
        require(set(doc)=={"action","ownerApprovalRef","confirmedAccountId","inventoryRevision","ordinals","compoundReadApproved"})
        return svc.select(doc["ownerApprovalRef"],doc["confirmedAccountId"],doc["inventoryRevision"],doc["ordinals"],doc["compoundReadApproved"])
    if action=="revoke-local":
        require(set(doc)=={"action","ownerApprovalRef"});return svc.revoke_local(doc["ownerApprovalRef"])
    raise Unavailable("Cal.com unavailable")
def allowed_peer(kind,uid,lookup=lambda user:pwd.getpwnam(user).pw_uid):
    if kind=="control":return uid==0
    if kind=="callback":return uid==lookup("www-data")
    if kind=="board":return uid==lookup("sidebar-apps-waypoint")
    return False
def handle(svc,kind,uid,raw,*,lookup=lambda user:pwd.getpwnam(user).pw_uid):
    try:
        require(allowed_peer(kind,uid,lookup))
        if kind=="callback":
            svc.callback(**parse_callback(raw));return callback_response()
        require(kind in ("control","board") and raw.endswith(b"\n") and 0<len(raw)<=MAX_INPUT)
        request=strict_load(raw[:-1])
        if kind=="control":return canonical(control(svc,request))+b"\n"
        summary,board=svc.read_board(request)
        return canonical({"summary":summary,"privateBoard":board})+b"\n"
    except Exception:
        if kind=="callback":return callback_response()
        if kind=="board":return canonical({"summary":DISCONNECTED,"privateBoard":None})+b"\n"
        return b'{"status":"unavailable"}\n'
def recv(conn,terminator):
    data=bytearray();deadline=time.monotonic()+3
    while len(data)<=MAX_INPUT:
        if data.endswith(terminator):return bytes(data)
        remaining=deadline-time.monotonic();require(remaining>0);conn.settimeout(remaining)
        part=conn.recv(min(2048,MAX_INPUT+1-len(data)))
        if not part:break
        data.extend(part)
    raise Unavailable("Cal.com unavailable")
def serve():
    require(os.geteuid()!=0 and os.environ.get("LISTEN_PID")==str(os.getpid()))
    config=strict_load(cred("client-config",4096));require(type(config)is dict and set(config)=={"owner","clientKind","enableBoard"})
    client_id=cred("calcom-client-id",256).decode("ascii")
    cfg=Configuration(config["owner"],client_id,config["enableBoard"],config["clientKind"]);cfg.verify()
    client_secret=cred("calcom-client-secret",8192).decode("ascii") if cfg.client_kind=="confidential" else None
    require(client_secret is None or token(client_secret))
    key=cred("vault-key",32);require(len(key)==32)
    board_key=cred("board-auth-key",32) if cfg.enable_board else None
    svc=CalService(cfg,EncryptedVault(STATE_DIR,key,cfg.owner),board_key=board_key,client_secret=client_secret)
    names=os.environ.get("LISTEN_FDNAMES","").split(":")
    require(len(names)==int(os.environ.get("LISTEN_FDS","0")) and len(set(names))==len(names) and set(names)==({"callback","control","board"} if cfg.enable_board else {"callback","control"}))
    monitor=selectors.DefaultSelector()
    for i,name in enumerate(names):
        sock=socket.socket(fileno=3+i)
        require(sock.family==socket.AF_UNIX and sock.type==socket.SOCK_STREAM and sock.getsockopt(socket.SOL_SOCKET,socket.SO_ACCEPTCONN)==1)
        monitor.register(sock,selectors.EVENT_READ,name)
    while True:
        for event,_ in monitor.select(timeout=5):
            conn,_=event.fileobj.accept();kind=event.data
            with conn:
                try:
                    conn.settimeout(3)
                    _,uid,_=struct.unpack("3i",conn.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,struct.calcsize("3i")))
                    require(allowed_peer(kind,uid))
                    raw=recv(conn,b"\r\n\r\n" if kind=="callback" else b"\n")
                    result=handle(svc,kind,uid,raw);require(len(result)<=262144)
                    conn.sendall(result)
                except Exception:
                    # No raw URLs, tokens, request bodies, provider/account
                    # details or errors printed to journald.
                    try:conn.sendall(callback_response() if kind=="callback" else b'{"status":"unavailable"}\n')
                    except OSError:pass
if __name__=="__main__":
    try:serve()
    except Exception:
        print("Cal.com standalone unavailable",file=sys.stderr);raise SystemExit(1) from None
