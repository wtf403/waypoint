"""Verify narrowly scoped private gateway context; no auth provider or state read.

The existing dedicated internal app token is already a service-to-service
boundary. This HMAC binds exact request bytes and short expiry to that trusted
boundary; it is NOT proof of human submit, and cannot authorize Learning writes.
"""
from __future__ import annotations
from hashlib import sha256
import base64,hmac,json,re,time
try:
    from .learning_store import VerifiedOwnerContext,READ
except ImportError:
    from learning_store import VerifiedOwnerContext,READ

MAX_BODY=16384
HEADER=b'x-waypoint-learning-context'
HEX=re.compile(r'[0-9a-f]{64}')
ENCODED=re.compile(rb'[A-Za-z0-9_-]{1,1536}\.[0-9a-f]{64}')
FIELDS={'schemaVersion','kind','ownerRef','sessionRef','scope','issuedAtMs','expiresAtMs','bodySha256'}

class ContextError(ValueError):pass
def require(ok):
    if not ok:raise ContextError('invalid internal Learning context')
def pairs(items):
    result={}
    for key,value in items:
        require(key not in result);result[key]=value
    return result
def bad(_):raise ContextError('invalid constant')
def decode(data):
    return json.loads(data.decode('utf-8'),object_pairs_hook=pairs,parse_constant=bad)

async def buffered_body(receive):
    data=bytearray()
    while True:
        chunk=await receive()
        require(chunk.get('type')=='http.request' and type(chunk.get('body',b'')) is bytes)
        part=chunk.get('body',b'')
        require(len(data)+len(part)<=MAX_BODY)
        data.extend(part)
        if not chunk.get('more_body',False):break
    return bytes(data)

def replay_body(receive,body):
    used=False
    async def next_message():
        nonlocal used
        if not used:
            used=True;return {'type':'http.request','body':body,'more_body':False}
        return await receive()
    return next_message

def verify_learning_context(raw,private_token,body,*,now_ms=None):
    try:
        require(type(raw) is bytes and ENCODED.fullmatch(raw) is not None and type(private_token) is bytes and len(body)<=MAX_BODY)
        encoded,sig=raw.split(b'.')
        expect=hmac.new(private_token,b'waypoint-learning-context-v1.'+encoded,sha256).hexdigest().encode('ascii')
        require(hmac.compare_digest(sig,expect))
        data=base64.b64decode(encoded+b'='*((4-len(encoded)%4)%4),altchars=b'-_',validate=True)
        require(base64.urlsafe_b64encode(data).rstrip(b'=')==encoded)
        ctx=decode(data)
        require(type(ctx) is dict and set(ctx)==FIELDS and type(ctx['schemaVersion']) is int and ctx['schemaVersion']==1 and
                ctx['kind']=='waypoint-learning-read' and ctx['scope']==READ)
        require(all(type(ctx[k]) is str and HEX.fullmatch(ctx[k]) is not None for k in ('ownerRef','sessionRef','bodySha256')))
        require(hmac.compare_digest(ctx['bodySha256'],sha256(body).hexdigest()))
        now=int(time.time()*1000) if now_ms is None else now_ms
        issued=ctx['issuedAtMs'];expiry=ctx['expiresAtMs']
        require(type(now) is int and type(issued) is int and type(expiry) is int and
                issued<=now+1000 and now<expiry and 0<expiry-issued<=30000)
        msg=decode(body)
        require(type(msg) is dict and (msg.get('method')=='tools/list' or
                (msg.get('method')=='tools/call' and type(msg.get('params')) is dict and
                 msg['params'].get('name')=='learning.list' and msg['params'].get('arguments',{})=={})))
        # No write authority can originate here, no caller-supplied owner or UI
        # boolean is accepted. Scope stays learning.read even if the underlying
        # bearer had unrelated progress-write permissions.
        return VerifiedOwnerContext(owner_ref=ctx['ownerRef'],session_ref=ctx['sessionRef'],
                                    scopes=frozenset((READ,)),authenticated=True,request_bound=True,
                                    explicit_user_submit=False,destructive_confirmed=False,transport='mcp-bearer')
    except (Exception,RecursionError):raise ContextError('invalid internal Learning context') from None
