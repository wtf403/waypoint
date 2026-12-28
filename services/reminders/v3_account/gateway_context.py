"""Verify dedicated owner-read exact gateway body integrity. Not mounted.
No authorization from caller JSON, generic internal token or a widget grant.
"""
import base64,hashlib,hmac,json,re
from .wire import exact,ref,alias,need,unique,bad
from .binding import VerifiedOwnerReadContext,BASE_SCOPE,READ_SCOPE,AUDIENCE,UI_CATALOG,UI_CURRENT
from .transport import accepted_binding

def validate(dedicated_key,header_values,body,policy,approved_client_ref,now_ms):
    try:
        need(type(dedicated_key) is bytes and len(dedicated_key)>=32 and type(header_values) is list and len(header_values)==1 and type(header_values[0]) is str and len(header_values[0])<=4096 and type(body) is bytes and 0<len(body)<=16384 and type(now_ms) is int and ref(approved_client_ref))
        encoded,sig=header_values[0].split('.')
        need(re.fullmatch(r'[A-Za-z0-9_-]+',encoded) and re.fullmatch(r'[a-f0-9]{64}',sig))
        expected=hmac.new(dedicated_key,('waypoint-reminders-owner-v3.'+encoded).encode('ascii'),hashlib.sha256).hexdigest();need(hmac.compare_digest(sig,expected))
        raw=base64.b64decode(encoded+'='*(-len(encoded)%4),altchars=b'-_',validate=True)
        need(base64.urlsafe_b64encode(raw).decode().rstrip('=')==encoded)
        d=json.loads(raw,object_pairs_hook=unique,parse_constant=bad)
        need(exact(d,('schemaVersion','kind','ownerRef','providerAccountRef','revision','sessionRef','clientRef','scope','audience','issuedAtMs','expiresAtMs','bodySha256')) and type(d['schemaVersion']) is int and d['schemaVersion']==1 and d['kind']=='waypoint-reminders-owner-read-v3' and d['scope']==READ_SCOPE and d['audience']==AUDIENCE and d['clientRef']==approved_client_ref and ref(d['sessionRef']) and type(d['issuedAtMs']) is int and type(d['expiresAtMs']) is int and d['issuedAtMs']<=now_ms<d['expiresAtMs']<=d['issuedAtMs']+30000 and d['bodySha256']==hashlib.sha256(body).hexdigest())
        need(accepted_binding(policy,policy.binding_ref) and (d['ownerRef'],d['providerAccountRef'],d['revision'])==(policy.owner_ref,policy.provider_account_ref,policy.revision))
        m=json.loads(body,object_pairs_hook=unique,parse_constant=bad);need(type(m) is dict)
        if m.get('method')!='tools/list':
            need(m.get('method')=='tools/call' and type(m.get('params')) is dict);p=m['params'];args=p.get('arguments',{})
            need((p.get('name')==UI_CATALOG and exact(args,())) or (p.get('name')==UI_CURRENT and exact(args,('list_alias',)) and alias(args['list_alias'],'list')))
        return VerifiedOwnerReadContext(d['ownerRef'],d['providerAccountRef'],d['revision'],d['sessionRef'],d['clientRef'],d['expiresAtMs']/1000,scopes=frozenset({BASE_SCOPE,READ_SCOPE}),verified=True)
    except Exception:return None
