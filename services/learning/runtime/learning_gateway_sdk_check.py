"""Actual SDK in-process fixture, fictional owner and private token only.
Cross-language signed envelope from Node test; no real auth or network.
"""
import asyncio,base64,hashlib,hmac,json,os,tempfile,time
from pathlib import Path
import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from learning_context import verify_learning_context,ContextError
from learning_store import LearningStore,VerifiedOwnerContext,READ,WRITE
from server import build

fixture=json.loads(Path("auth/learning-envelope-fixture.json").read_text())
TOKEN=fixture["token"].encode();BODY=base64.b64decode(fixture["body"])
raw=fixture["envelope"].encode()
grant=verify_learning_context(raw,TOKEN,BODY,now_ms=fixture["nowMs"])
assert grant.owner_ref==fixture["ownerRef"] and grant.scopes==frozenset((READ,))
assert grant.authenticated and grant.request_bound and not grant.explicit_user_submit and not grant.destructive_confirmed
catalog_fixture=json.loads(Path("auth/learning-catalog-fixture.json").read_text())
catalog_body=base64.b64decode(catalog_fixture['body']);catalog_raw=catalog_fixture['envelope'].encode()
assert verify_learning_context(catalog_raw,TOKEN,catalog_body,now_ms=catalog_fixture['nowMs']).scopes==frozenset((READ,))
try:verify_learning_context(catalog_raw,TOKEN,BODY,now_ms=catalog_fixture['nowMs'])
except ContextError:pass
else:raise AssertionError('discovery grant reused for data read')
for envelope,body,now in ((raw[:-1]+(b'0' if raw[-1:]!=b'0' else b'1'),BODY,fixture["nowMs"]),
                          (raw,BODY+b' ',fixture["nowMs"]), (raw,BODY,fixture["nowMs"]+31000)):
    try:verify_learning_context(envelope,TOKEN,body,now_ms=now)
    except ContextError:pass
    else:raise AssertionError('invalid Learning envelope accepted')

def sign(body,*,owner_ref=grant.owner_ref,scope=READ):
    now=int(time.time()*1000)
    context={"schemaVersion":1,"kind":"waypoint-learning-read","ownerRef":owner_ref,
             "sessionRef":grant.session_ref,"scope":scope,"issuedAtMs":now,"expiresAtMs":now+30000,
             "bodySha256":hashlib.sha256(body).hexdigest()}
    enc=base64.urlsafe_b64encode(json.dumps(context,separators=(",",":")).encode()).rstrip(b'=')
    return (enc+b'.'+hmac.new(TOKEN,b'waypoint-learning-context-v1.'+enc,hashlib.sha256).hexdigest().encode()).decode()

class FixtureTransport(httpx2.AsyncBaseTransport):
    def __init__(self,app,mode):
        self.inner=httpx2.ASGITransport(app=app);self.mode=mode
    async def handle_async_request(self,request):
        if request.method=='POST':
            body=await request.aread()
            msg=json.loads(body)
            if (msg.get('method')=='tools/list' or (msg.get('method')=='tools/call' and msg.get('params',{}).get('name')=='learning.list')) and self.mode in ('read','other'):
                request.headers['x-waypoint-learning-context']=sign(body,owner_ref=grant.owner_ref if self.mode=='read' else 'b'*64)
        return await self.inner.handle_async_request(request)
    async def aclose(self):await self.inner.aclose()

async def check(path,enabled,mode):
    app=build(TOKEN,learning_path=path if enabled else None)
    inner=app.app;url='http://127.0.0.1:31121/life-os/mcp'
    async with inner.router.lifespan_context(inner):
        async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app),trust_env=False) as anonymous:
            assert (await anonymous.get(url)).status_code==401
        if enabled:
            async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app),trust_env=False,headers={'Authorization':'Bearer '+TOKEN.decode()}) as fixed:
                msg=json.dumps({'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':'learning.list','arguments':{}}},separators=(',',':')).encode()
                response=await fixed.post(url,content=msg,headers={'content-type':'application/json','x-waypoint-learning-context':sign(msg,scope=WRITE)})
                assert response.status_code==401
        async with httpx2.AsyncClient(transport=FixtureTransport(app,mode),trust_env=False,headers={'Authorization':'Bearer '+TOKEN.decode()}) as client:
            async with streamable_http_client(url,http_client=client) as (read,write):
                async with ClientSession(read,write) as session:
                    await session.initialize()
                    tools={x.name:x for x in (await session.list_tools()).tools}
                    assert 'life_os.open' in tools and 'waypoint.widget_stats' in tools and 'waypoint.habit_complete' not in tools
                    assert not any(k.startswith('learning.') and k!='learning.list' for k in tools)
                    if not enabled:assert 'learning.list' not in tools;return
                    if mode in ('read','other'):
                        assert tools['learning.list'].annotations.read_only_hint and tools['learning.list'].meta['ui']['visibility']==['app']
                        assert tools['learning.list'].meta['securitySchemes']==[{'type':'oauth2','scopes':['waypoint.mcp.read','learning.read']}]
                    else:assert 'learning.list' not in tools
                    result=(await session.call_tool('learning.list',{})).structured_content
                    if mode=='read':
                        assert result['status']=='ready' and len(result['folders'])==1 and result['folders'][0]['title']=='Fictional reference folder'
                    elif mode=='other':
                        assert result['status']=='ready' and result['folders']==[]
                    else:assert result['status']=='unavailable' and result['reason']=='unauthorized'

async def main():
    with tempfile.TemporaryDirectory() as folder:
        parent=Path(folder).resolve();os.chmod(parent,0o700);path=parent/'fixture.sqlite'
        # Disabled runtime must neither register nor initialize Learning storage.
        await check(path,False,'none');assert not path.exists()
        store=LearningStore(path)
        simulated=VerifiedOwnerContext(grant.owner_ref,grant.session_ref,frozenset((READ,WRITE)),True,True,True,False,transport='mcp-bearer')
        # Synthetic setup of one row, NOT through the current server route.
        action='create_folder';payload={'title':'Fictional reference folder'};req='fixture-request'
        intent=store.prepare(simulated,action,payload,req);store.commit(simulated,action,payload,req,intent['confirmation'])
        for mode in ('none','other','read'):await check(path,True,mode)
    print('PASS cross-language exact-body HMAC, tamper/expiry/write denial, actual SDK default-off/no write tools, authenticated owner-scoped Learning.list; unrelated native/progress tools retained.')
if __name__=='__main__':asyncio.run(main())
