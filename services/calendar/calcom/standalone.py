"""Optional standalone owner Cal.com control and read-only board service core.

No live startup, account login, grant or callback registration in this source
artifact. Future explicitly approved service loads its own vault/HMAC keys and
client ID and, only for confidential clients, encrypted client secret; no ChatGPT/session token import.
"""
from __future__ import annotations
from base64 import urlsafe_b64encode
from dataclasses import dataclass
from datetime import datetime,timezone
import hashlib,hmac,http.client,json,os,re,secrets,ssl,stat,tempfile,time
from pathlib import Path
from threading import RLock
from urllib.parse import urlencode
from zoneinfo import ZoneInfo
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from calcom_calendar import Grant,SCOPES,ORIGIN,ENDPOINTS,MAX_BYTES,MAX_CALENDARS,MAX_SELECTED
from composition import (APP_SCOPE,CONSENT,Policy,VerifiedRequest,SelectedGrant,
    BoundCalendarBoard,DISCONNECTED,strict_load,text,integer)

CALLBACK="https://waypoint.403.wtf/calcom/oauth/callback"
AUTHORIZE="https://app.cal.com/auth/oauth2/authorize"
TOKEN_PATH="/v2/auth/oauth2/token"
MAX_SECRET=8192
MAX_STATE_BYTES=128*1024
VAULT_AAD=b"waypoint-calcom-private-v1"
STATE_TTL=600
MAX_APPROVALS=128
READ_AUD="waypoint-calcom-board-v1"

class Unavailable(RuntimeError):pass

def require(ok):
    if not ok:raise Unavailable("Cal.com unavailable")
def sha(raw):return hashlib.sha256(raw).hexdigest()
def canonical(value):return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()
def b64(raw):return urlsafe_b64encode(raw).decode().rstrip("=")
def token(value):return type(value)is str and 1<=len(value)<=MAX_SECRET and re.fullmatch(r"[^\s\x00-\x1f\x7f]+",value) is not None and value.isascii()
def ref(value):return type(value)is str and re.fullmatch(r"[A-Za-z0-9_.:~-]{8,256}",value) is not None
def exact_scopes(value):
    return type(value)is str and len(value.split())==len(SCOPES) and frozenset(value.split())==SCOPES

class EncryptedVault:
    """Dedicated service-owned 0700 directory; single AES-GCM 0600 state file."""
    def __init__(self,directory:Path,key:bytes,owner:str,*,fixture=False):
        require(fixture is True or os.geteuid()!=0)
        require(directory.is_absolute() and directory.resolve()==directory and type(key)is bytes and len(key)==32 and ref(owner))
        s=directory.lstat();require(stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o700)
        self.path=directory/"vault.enc";self.key=AESGCM(key);self.owner=owner
    def load(self):
        if not self.path.exists() and not self.path.is_symlink():
            return {"schema":1,"owner":self.owner,"state":"disconnected","usedApprovals":[],"usedNonces":[]}
        require(self.path.resolve()==self.path)
        fd=os.open(self.path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,"rb") as f:
            s=os.fstat(f.fileno());require(stat.S_ISREG(s.st_mode) and s.st_uid==os.geteuid() and s.st_nlink==1 and stat.S_IMODE(s.st_mode)==0o600 and 28<s.st_size<=MAX_STATE_BYTES)
            raw=f.read(MAX_STATE_BYTES+1);require(len(raw)==s.st_size)
        try:doc=json.loads(self.key.decrypt(raw[:12],raw[12:],VAULT_AAD))
        except Exception:raise Unavailable("Cal.com unavailable") from None
        require(type(doc)is dict and doc.get("schema")==1 and doc.get("owner")==self.owner)
        return doc
    def save(self,doc):
        require(type(doc)is dict and doc.get("schema")==1 and doc.get("owner")==self.owner)
        plain=canonical(doc);require(len(plain)<=MAX_STATE_BYTES-28)
        nonce=secrets.token_bytes(12);raw=nonce+self.key.encrypt(nonce,plain,VAULT_AAD)
        if self.path.exists() or self.path.is_symlink():self.load()
        fd,name=tempfile.mkstemp(prefix=".calcom-vault-",dir=self.path.parent)
        try:
            with os.fdopen(fd,"wb") as out:
                os.fchmod(out.fileno(),0o600);out.write(raw);out.flush();os.fsync(out.fileno())
            os.replace(name,self.path)
            directory=os.open(self.path.parent,os.O_RDONLY|os.O_DIRECTORY)
            try:os.fsync(directory)
            finally:os.close(directory)
        finally:
            if os.path.exists(name):os.unlink(name)

class CalHTTP:
    """No proxies, arbitrary URL, redirects, write API or raw response logging."""
    def request(self,method,path,query,headers,body,timeout,limit):
        require(method in ("GET","POST") and 0<timeout<=10 and 0<limit<=MAX_BYTES)
        require((method=="GET" and path in ENDPOINTS and body is None) or
                (method=="POST" and path==TOKEN_PATH and not query and type(body)is bytes and len(body)<=32_768))
        require(type(query)is tuple and all(type(x)is tuple and len(x)==2 and all(type(v)is str and len(v)<=1024 for v in x) for x in query))
        deadline=time.monotonic()+timeout
        conn=http.client.HTTPSConnection("api.cal.com",timeout=timeout,context=ssl.create_default_context())
        try:
            target=path+("?" + urlencode(query) if query else "")
            require(len(target)<=8192)
            conn.request(method,target,body=body,headers=headers)
            response=conn.getresponse()
            require(response.status not in (301,302,303,307,308))
            require(response.getheader("Content-Encoding") in (None,"identity"))
            out=bytearray()
            while True:
                remaining=deadline-time.monotonic();require(remaining>0)
                if conn.sock is not None:conn.sock.settimeout(remaining)
                block=response.read1(min(8192,limit+1-len(out)))
                out.extend(block);require(len(out)<=limit)
                if not block:break
            require(time.monotonic()<deadline)
            return response.status,bytes(out)
        except (OSError,ValueError,http.client.HTTPException):raise Unavailable("Cal.com unavailable") from None
        finally:conn.close()

@dataclass(frozen=True)
class Configuration:
    owner:str
    client_id:str
    enable_board:bool=False
    client_kind:str="public"
    def verify(self):
        require(ref(self.owner) and type(self.client_id)is str and re.fullmatch(r"[A-Za-z0-9_.~-]{1,256}",self.client_id)
                and type(self.enable_board)is bool and type(self.client_kind)is str and self.client_kind in ("public","confidential"))

class CalService:
    def __init__(self,config:Configuration,vault:EncryptedVault,http=None,*,board_key=None,client_secret=None,now=time.time):
        config.verify();require(vault.owner==config.owner)
        require((config.enable_board and type(board_key)is bytes and len(board_key)==32) or (not config.enable_board and board_key is None))
        require((config.client_kind=="confidential" and token(client_secret)) or (config.client_kind=="public" and client_secret is None))
        self.config=config;self.vault=vault;self.http=http or CalHTTP();self.key=board_key;self.now=now;self.lock=RLock()
        self._client_secret=client_secret
        self.binding=sha(canonical({"clientId":config.client_id,"clientKind":config.client_kind,"redirect":CALLBACK,"scopes":sorted(SCOPES)}))
    def _now(self):return int(self.now())
    def _bound(self,d):
        require(d.get("clientBinding")==self.binding)
    def _approval(self,doc,reference):
        # Only root-peer local control can call these. Still require separate
        # exact owner approval reference and one use; never callback/browser.
        require(ref(reference));mark=sha(reference.encode())
        used=doc["usedApprovals"];require(type(used)is list and mark not in used and len(used)<MAX_APPROVALS)
        used.append(mark)
    def begin(self,approval,zone):
        """Owner-approved OAuth PKCE enrollment. No token or account read."""
        with self.lock:
            d=self.vault.load();require(d["state"] in ("disconnected","reauthorize","revoked"))
            require(type(zone)is str and 0<len(zone)<=80);ZoneInfo(zone)
            self._approval(d,approval)
            state=b64(secrets.token_bytes(32));verifier=b64(secrets.token_bytes(48)) if self.config.client_kind=="public" else None
            revision=b64(secrets.token_bytes(24))
            d.update(state="awaiting_callback",zone=zone,revision=revision,clientBinding=self.binding,pending={
                "stateHash":sha(state.encode()),"expires":self._now()+STATE_TTL})
            if verifier is not None:d["pending"]["verifier"]=verifier
            for x in ("tokens","account","inventory","selected"):d.pop(x,None)
            self.vault.save(d)
            query=(("client_id",self.config.client_id),("redirect_uri",CALLBACK),("state",state),
                   ("scope"," ".join(sorted(SCOPES))))
            if verifier is not None:query+=(("code_challenge",b64(hashlib.sha256(verifier.encode()).digest())),("code_challenge_method","S256"))
            return AUTHORIZE+"?"+urlencode(query)
    def _token(self,params):
        # Cal.com currently documents two mutually exclusive token request
        # schemas. The confidential DTO rejects code_verifier as unknown;
        # never probe mixed/unsupported parameters or fall back between modes.
        common={"client_id","grant_type"};require(params.get("client_id")==self.config.client_id)
        if params.get("grant_type")=="authorization_code":
            need_fields=common|{"redirect_uri","code"}
            if self.config.client_kind=="public":need_fields|={"code_verifier"}
            require(set(params)==need_fields and params.get("redirect_uri")==CALLBACK)
        else:require(params.get("grant_type")=="refresh_token" and set(params)==common|{"refresh_token"})
        if self.config.client_kind=="confidential":params={**params,"client_secret":self._client_secret}
        status,raw=self.http.request("POST",TOKEN_PATH,(),{"Content-Type":"application/json","Accept":"application/json"},canonical(params),8,32*1024)
        require(status==200)
        data=strict_load(raw)
        require(type(data)is dict and token(data.get("access_token")) and token(data.get("refresh_token"))
                and type(data.get("token_type"))is str and data["token_type"].lower()=="bearer"
                and type(data.get("expires_in"))is int and 0<data["expires_in"]<=1800 and exact_scopes(data.get("scope")))
        return {"access":data["access_token"],"refresh":data["refresh_token"],"expires":self._now()+data["expires_in"]}
    def callback(self,*,state,code=None,denied=False):
        """No owner/client/scope supplied by browser. Consume before exchange."""
        with self.lock:
            d=self.vault.load();self._bound(d);p=d.get("pending")
            require(d["state"]=="awaiting_callback" and type(p)is dict and p["expires"]>self._now()
                    and ref(state) and hmac.compare_digest(p["stateHash"],sha(state.encode())))
            d.pop("pending");d["state"]="reauthorize";self.vault.save(d)
            if denied:return False
            require(token(code))
            # Ambiguous provider result leaves durable consumed state; no replay.
            params={"client_id":self.config.client_id,"grant_type":"authorization_code","redirect_uri":CALLBACK,"code":code}
            if self.config.client_kind=="public":params["code_verifier"]=p["verifier"]
            d["tokens"]=self._token(params)
            d["state"]="authorized-needs-selection";self.vault.save(d);return True
    def _access(self,d):
        self._bound(d)
        require(d["state"] in ("authorized-needs-selection","account-confirmation-ready","inventory-ready","ready") and type(d.get("tokens"))is dict)
        t=d["tokens"];require(token(t.get("access")) and token(t.get("refresh")))
        if self._now()+30<t["expires"]:return t["access"]
        # Serial refresh; invalidate before single network call, persist new
        # credentials atomically. Failure/uncertain rotation needs re-consent.
        resume=d["state"];refresh=t["refresh"]
        d["state"]="reauthorize";d.pop("tokens");self.vault.save(d)
        d["tokens"]=self._token({"client_id":self.config.client_id,"grant_type":"refresh_token","refresh_token":refresh})
        d["state"]=resume;self.vault.save(d);return d["tokens"]["access"]
    def _get(self,d,path,query=(),headers=None,timeout=1.2):
        require(path in ENDPOINTS and 0<timeout<=1.2)
        expected={"Accept":"application/json"}
        if ENDPOINTS[path]:expected["cal-api-version"]=ENDPOINTS[path]
        require(headers is None or headers==expected)
        # A board must prime the token before its short provider read budget.
        t=d.get("tokens");require(type(t)is dict and token(t.get("access")) and self._now()<t["expires"])
        expected["Authorization"]="Bearer "+t["access"]
        status,raw=self.http.request("GET",path,query,expected,None,timeout,MAX_BYTES)
        if status in (401,403):self._invalidate(d)
        return status,raw
    def _invalidate(self,d):
        d["state"]="reauthorize"
        for k in ("tokens","inventory","selected"):d.pop(k,None)
        self.vault.save(d)
    def _profile(self,d):
        status,raw=self._get(d,"/v2/me");require(status==200)
        profile=strict_load(raw);require(type(profile)is dict and profile.get("status")=="success" and type(profile.get("data"))is dict and integer(profile["data"].get("id")))
        account=profile["data"]["id"]
        if d.get("account",account)!=account:
            self._invalidate(d);raise Unavailable("Cal.com unavailable")
        name=profile["data"].get("username")
        return account,name if text(name,120) else None
    def account(self,approval):
        """Separate profile-only read to confirm the provider account BEFORE
        any compound connected-calendar inventory or account labels are read."""
        with self.lock:
            d=self.vault.load();self._bound(d);require(d["state"] in ("authorized-needs-selection","account-confirmation-ready"))
            self._approval(d,approval);self.vault.save(d)
            self._access(d)
            account,name=self._profile(d)
            d.update(account=account,state="account-confirmation-ready");self.vault.save(d)
            return {"status":"confirm-account","accountId":account,"accountDisplay":name}
    def inventory(self,approval,confirmed_account_id):
        """Owner separately confirms the exact Cal.com account and approves
        the compound inventory read; never read another account's calendars."""
        with self.lock:
            d=self.vault.load();self._bound(d);require(d["state"] in ("account-confirmation-ready","inventory-ready") and integer(confirmed_account_id) and confirmed_account_id==d.get("account"))
            self._approval(d,approval);self.vault.save(d)
            self._access(d)
            account,name=self._profile(d);require(account==confirmed_account_id)
            b,raw=self._get(d,"/v2/calendars");require(b==200)
            value=strict_load(raw);require(value.get("status")=="success" and type(value.get("data"))is dict)
            groups=value["data"].get("connectedCalendars");require(type(groups)is list and len(groups)<=MAX_CALENDARS)
            pairs=[];labels=[];seen=set();total=0
            for group in groups:
                require(type(group)is dict and type(group.get("calendars"))is list and len(group["calendars"])<=MAX_CALENDARS)
                for row in group["calendars"]:
                    total+=1;require(total<=MAX_CALENDARS and type(row)is dict and integer(row.get("credentialId")) and
                          text(row.get("externalId"),512) and type(row.get("isSelected"))is bool)
                    pair=(row["credentialId"],row["externalId"]);require(pair not in seen);seen.add(pair)
                    if not row["isSelected"] or "," in pair[1]:continue
                    pairs.append(list(pair));label=row.get("name")
                    labels.append({"ordinal":len(pairs),"label":label if text(label,120) else f"Calendar {len(pairs)}",
                                   "provider":row.get("integration") if text(row.get("integration"),64) else "unknown"})
            require(bool(pairs))
            # Persist only provisional exact pairs encrypted, not raw response,
            # names/email/profile. Owner's isolated control response lists labels.
            inv=b64(secrets.token_bytes(18));d.update(account=account,inventory={"pairs":pairs,"account":account,"revision":inv,"expires":self._now()+600},state="inventory-ready")
            self.vault.save(d)
            return {"revision":inv,"accountId":account,"accountDisplay":name,"choices":labels}
    def select(self,approval,confirmed_account_id,inventory_revision,ordinals,compound_read_approved):
        """Owner chooses selected provider calendars; no provider write/read."""
        with self.lock:
            d=self.vault.load();self._bound(d);inv=d.get("inventory")
            require(d["state"]=="inventory-ready" and compound_read_approved is True and type(inv)is dict and
                    integer(confirmed_account_id) and confirmed_account_id==d.get("account")==inv.get("account") and
                    inv["revision"]==inventory_revision and inv["expires"]>self._now())
            require(type(ordinals)is list and 1<=len(ordinals)<=MAX_SELECTED and all(type(i)is int and 1<=i<=len(inv["pairs"]) for i in ordinals) and len(set(ordinals))==len(ordinals))
            self._approval(d,approval)
            d.update(state="ready",selected=[inv["pairs"][i-1] for i in ordinals]);d.pop("inventory")
            self.vault.save(d)
            return {"status":"ready","selectedCount":len(d["selected"])}
    def status(self):
        with self.lock:
            d=self.vault.load()
            if d["state"] not in ("disconnected","revoked") and d.get("clientBinding")!=self.binding:
                return {"status":"reauthorize","selectedCount":0,"boardEnabled":self.config.enable_board}
            return {"status":d["state"],"selectedCount":len(d.get("selected",[])),"boardEnabled":self.config.enable_board}
    def revoke_local(self,approval):
        """Forget local grant/tokens without calling an undocumented endpoint.
        Owner can also revoke the client through Cal.com's normal account UI."""
        with self.lock:
            d=self.vault.load();self._approval(d,approval)
            clean={"schema":1,"owner":d["owner"],"state":"revoked","usedApprovals":d["usedApprovals"],"usedNonces":[]}
            self.vault.save(clean);return {"status":"revoked"}
    def read_board(self,envelope):
        """Exact signed request-bound app identity, not socket peer alone."""
        if not self.config.enable_board:return DISCONNECTED,None
        with self.lock:
            d=self.vault.load()
            try:
                self._bound(d)
                require(d["state"]=="ready" and type(envelope)is dict and set(envelope)=={"claims","mac"})
                claims=envelope["claims"];mac=envelope["mac"];require(type(claims)is dict and set(claims)=={"aud","owner","revision","scope","appOnly","action","expires","nonce"})
                require(type(mac)is str and re.fullmatch(r"[a-f0-9]{64}",mac) and
                        hmac.compare_digest(mac,hmac.new(self.key,canonical(claims),hashlib.sha256).hexdigest()))
                now=self._now();require(claims["aud"]==READ_AUD and claims["owner"]==self.config.owner and claims["revision"]==d["revision"]
                    and claims["scope"]==APP_SCOPE and claims["appOnly"] is True and claims["action"]=="read-calendar-board"
                    and type(claims["expires"])is int and now<claims["expires"]<=now+30 and ref(claims["nonce"]))
                used=[x for x in d["usedNonces"] if x[1]>now]
                require(len(used)<256 and all(x[0]!=claims["nonce"] for x in used))
                used.append([claims["nonce"],claims["expires"]]);d["usedNonces"]=used;self.vault.save(d)
                self._access(d)
                require(self._now()<claims["expires"])
                grant=Grant(self.config.owner,d["account"],d["revision"],SCOPES,d["zone"],False)
                selected=SelectedGrant(CONSENT,grant,tuple(tuple(x) for x in d["selected"]),True)
                ctx=VerifiedRequest(self.config.owner,d["revision"],frozenset((APP_SCOPE,)),True,True,True)
                def current():
                    return d["state"]=="ready" and self._now()<claims["expires"]
                def transport(g,url,query,headers,t):
                    require(g==grant and current() and url.startswith(ORIGIN))
                    status,raw=self._get(d,url[len(ORIGIN):],query,headers,t)
                    return status,raw
                policy=Policy(True,lambda:ctx if current() else None,lambda owner:selected if current() and owner==self.config.owner else None,lambda g:g==selected and current(),transport,now=lambda:datetime.fromtimestamp(self._now(),timezone.utc))
                summary,private=BoundCalendarBoard(policy).read(self.config.owner)
                if current() and summary.get("connection")=="reauthorize":self._invalidate(d)
                return summary,private
            except Exception:return DISCONNECTED,None
