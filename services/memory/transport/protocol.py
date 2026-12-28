"""Private finite recent-only IPC framing/authentication. Standard library only.

Transport credentials are externally provisioned by a separately reviewed
service-manager configuration. Nothing here reads keys or opens sockets.
"""
import base64, hashlib, hmac, json, re, struct
from datetime import timedelta
from ..recent.provider_recent import (OPAQUE,UUID,SCOPE,MAX_PROOF,MAX_EXCERPT,MAX_ROWS,
   WINDOWS,parse_time,time_string)
import unicodedata

VERSION=1
AUDIENCE="waypoint-mem0-recent-v1"
CHANNELS=("control","read")
REQUEST_MAX=2048
RESPONSE_MAX=8192
NONCE=re.compile(r"[A-Za-z0-9_-]{43}")
B64=re.compile(r"[A-Za-z0-9_-]+")
DOMAIN=b"waypoint-mem0-recent-v1\x00"
class ProtocolError(ValueError):pass

def require(value):
    if not value:raise ProtocolError("recent transport unavailable")

def exact(obj,keys):return type(obj) is dict and set(obj)==set(keys)
def opaque(x):return type(x) is str and bool(OPAQUE.fullmatch(x))
def nonce(x):return type(x) is str and bool(NONCE.fullmatch(x))
def valid_key(key):return type(key) is bytes and len(key)==32
def b64e(value):return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")
def b64d(value):
    require(type(value) is str and bool(B64.fullmatch(value)))
    try:out=base64.urlsafe_b64decode(value+"="*((-len(value))%4));require(b64e(out)==value);return out
    except Exception:raise ProtocolError("invalid envelope") from None

def _unique(pairs):
    out={}
    for k,v in pairs:
        require(k not in out);out[k]=v
    return out
def _bad(_):raise ProtocolError("invalid envelope")
def decode_json(raw):
    try:
        result=json.loads(raw.decode("utf-8",errors="strict"),object_pairs_hook=_unique,parse_constant=_bad)
        require(type(result) is dict);return result
    except Exception:raise ProtocolError("invalid envelope") from None
def encode_json(value):
    try:return json.dumps(value,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode("utf-8")
    except Exception:raise ProtocolError("invalid envelope") from None

def _mac(channel,direction,key,data):
    require(channel in CHANNELS and direction in ("request","response") and valid_key(key))
    return hmac.new(key,DOMAIN+channel.encode()+b"\x00"+direction.encode()+b"\x00"+data,hashlib.sha256).digest()

def make_frame(value,channel,direction,key):
    limit=REQUEST_MAX if direction=="request" else RESPONSE_MAX
    raw=encode_json(value)
    body=encode_json({"body":b64e(raw),"mac":b64e(_mac(channel,direction,key,raw))})
    require(0<len(body)<=limit)
    return struct.pack("!I",len(body))+body

def open_frame(frame,channel,direction,key):
    limit=REQUEST_MAX if direction=="request" else RESPONSE_MAX
    require(type(frame) is bytes and 4<len(frame)<=4+limit and struct.unpack("!I",frame[:4])[0]==len(frame)-4)
    outer=decode_json(frame[4:]);require(exact(outer,("body","mac")) and nonce(outer["mac"]))
    raw=b64d(outer["body"]);mac=b64d(outer["mac"])
    require(hmac.compare_digest(mac,_mac(channel,direction,key,raw)))
    result=decode_json(raw);return result

def valid_request(data,channel,now):
    require(exact(data,("version","audience","channel","action","nonce","issuedAt","expiresAt","payload"))
        and type(data["version"]) is int and data["version"]==VERSION and data["audience"]==AUDIENCE
        and data["channel"]==channel and nonce(data["nonce"])
        and all(type(data[k]) is int for k in ("issuedAt","expiresAt"))
        and data["issuedAt"]<=now<data["expiresAt"] and 0<data["expiresAt"]-data["issuedAt"]<=MAX_PROOF)
    payload=data["payload"];control=channel=="control"
    common=("accountRef","sessionRef","consentRef","bindingRef","scope")
    keys=(*common,"windowDays","decisionAt","grantExpiresAt") if control else common
    require(data["action"] in (("approve","revoke") if control else ("recent",))
        and exact(payload,keys) and all(opaque(payload[k]) for k in common[:-1]) and payload["scope"]==SCOPE)
    if control:require(type(payload["windowDays"]) is int and payload["windowDays"] in WINDOWS
        and type(payload["decisionAt"]) is int and type(payload["grantExpiresAt"]) is int
        and 0<payload["grantExpiresAt"]-payload["decisionAt"]<=300
        and payload["decisionAt"]<=data["issuedAt"])
    return data

def bounded_projection(data):
    """Exact private projection, no exception/raw record/raw ids beyond current five."""
    if type(data) is dict and data=={"status":"unavailable"}:return {"status":"unavailable"}
    try:
        require(exact(data,("status","rows","windowDays","observedAt")) and data["status"]=="ready"
          and type(data["windowDays"]) is int and data["windowDays"] in WINDOWS
          and type(data["rows"]) is list and len(data["rows"])<=MAX_ROWS)
        observed=parse_time(data["observedAt"]);last=observed;lower=observed-timedelta(days=data["windowDays"])
        seen=set();rows=[]
        for row in data["rows"]:
            require(exact(row,("id","createdAt","text")) and type(row["id"]) is str and UUID.fullmatch(row["id"])
               and row["id"] not in seen and type(row["text"]) is str and 1<=len(row["text"])<=MAX_EXCERPT
               and row["text"].strip() and not any(unicodedata.category(c).startswith("C") for c in row["text"]))
            when=parse_time(row["createdAt"]);require(lower<=when<=last);last=when;seen.add(row["id"])
            rows.append({"id":row["id"],"createdAt":time_string(when),"text":row["text"]})
        return {"status":"ready","rows":rows,"windowDays":data["windowDays"],"observedAt":time_string(observed)}
    except Exception:return {"status":"unavailable"}

def response(value,channel,nonce_value,now):
    require(channel in CHANNELS and nonce(nonce_value) and type(now) is int)
    result=bounded_projection(value) if channel=="read" else {"status":"ok" if value is True else "unavailable"}
    return {"version":VERSION,"audience":AUDIENCE,"channel":channel,"nonce":nonce_value,"issuedAt":now,"result":result}
