"""Finite separate write-only IPC. No keys or paths read, no provider state."""
import hashlib,hmac,struct
from ...transport.protocol import (encode_json,decode_json,b64e,b64d,exact,
                                   nonce,opaque,valid_key,require)
from ..ingestion import SCOPE,prepare_drop
AUDIENCE="waypoint-mem0-capture-v1"
DOMAIN=(AUDIENCE+"\x00").encode()
REQUEST_MAX=8192
RESPONSE_MAX=1024
UNAVAILABLE={"status":"unavailable","count":0}
UNCERTAIN={"status":"uncertain","count":0}

def _mac(key,direction,raw):
    require(valid_key(key) and direction in ("request","response"))
    return hmac.new(key,DOMAIN+direction.encode()+b"\x00"+raw,hashlib.sha256).digest()

def frame(value,direction,key):
    raw=encode_json(value); limit=REQUEST_MAX if direction=="request" else RESPONSE_MAX
    body=encode_json({"body":b64e(raw),"mac":b64e(_mac(key,direction,raw))})
    require(0<len(body)<=limit)
    return struct.pack("!I",len(body))+body

def open_frame(raw,direction,key):
    limit=REQUEST_MAX if direction=="request" else RESPONSE_MAX
    require(type(raw) is bytes and 4<len(raw)<=limit+4 and struct.unpack("!I",raw[:4])[0]==len(raw)-4)
    outer=decode_json(raw[4:]);require(exact(outer,("body","mac")) and nonce(outer["mac"]))
    body=b64d(outer["body"]);digest=b64d(outer["mac"])
    require(hmac.compare_digest(digest,_mac(key,direction,body)))
    return decode_json(body)

def request(value,now):
    require(exact(value,("version","audience","action","nonce","issuedAt","expiresAt","payload"))
        and type(value["version"]) is int and value["version"]==1 and value["audience"]==AUDIENCE
        and value["action"]=="save" and nonce(value["nonce"])
        and all(type(value[k]) is int for k in ("issuedAt","expiresAt"))
        and value["issuedAt"]<=now<value["expiresAt"] and 0<value["expiresAt"]-value["issuedAt"]<=30)
    p=value["payload"]
    require(exact(p,("accountRef","sessionRef","consentRef","bindingRef","scope","digest","text","decisionAt"))
        and all(opaque(p[k]) for k in ("accountRef","sessionRef","consentRef","bindingRef"))
        and p["scope"]==SCOPE and type(p["decisionAt"]) is int
        and value["issuedAt"]-5<=p["decisionAt"]<=value["issuedAt"])
    draft=prepare_drop("text",p["text"])
    require(p["digest"]==draft.digest)
    return value,draft

def result(value):
    if (exact(value,("status","count")) and type(value["count"]) is int and
       ((value["status"]=="saved" and value["count"]==1) or
        (value["status"] in ("denied","unavailable","uncertain") and value["count"]==0))):
        return {"status":value["status"],"count":value["count"]}
    return dict(UNCERTAIN)

def response(value,req,now):
    return {"version":1,"audience":AUDIENCE,"nonce":req["nonce"],"issuedAt":now,"result":result(value)}
