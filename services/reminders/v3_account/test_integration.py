"""No-network fictional local Unix fixture; actual v3 provider/account scope source.
Mac injects only fictional peer UID. No live socket, systemctl, provider startup,
credentials, external account or real grant. Production peer remains Linux SO_PEERCRED.
"""
import asyncio,copy,dataclasses,json,os,pathlib,sys,tempfile,types,unittest
from datetime import datetime,timezone
from contextlib import asynccontextmanager
from .binding import AccountReadBinding,VerifiedOwnerReadContext,BASE_SCOPE,READ_SCOPE
from .transport import AccountSocketReader,BoundAccountConsent,dispatch
from .wire import read_frame,send_frame,unavailable
# Explicit isolated source dependency for integration fixture only, never runtime.
fixture_path=os.environ.get('WAYPOINT_V3_PROVIDER_FIXTURE')
if not fixture_path:raise RuntimeError('exact fictional provider fixture path required')
sys.path[:0]=[fixture_path,str(pathlib.Path(fixture_path)/'tests')]
import test_account_read_scope as f
from reminders_mcp.owner_account_read_mcp import AccountTools,CATALOG_TOOL,CURRENT_TOOL

class Tests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=f.AccountReadTests('test_disabled_and_legacy_selected_grant_cannot_discover_or_read');self.f.setUp()
        self.b=BoundAccountConsent('b'*32,f.OWNER,f.ACCOUNT,f.REV,active=True,all_private_read=True,shared_discovery_acknowledged=True)
        self.now=datetime(2026,12,26,12,tzinfo=timezone.utc);self.client='c'*32
        self.g=VerifiedOwnerReadContext(f.OWNER,f.ACCOUNT,f.REV,'s'*32,self.client,self.now.timestamp()+90,scopes=frozenset({BASE_SCOPE,READ_SCOPE}),verified=True)
        self.provider_starts=0;self.legacy_calls=0;self.allow=True;self.peer=123;self.bad_catalog=False;self.provider_fail=False
        self.temp=tempfile.TemporaryDirectory(prefix='v3-fictional.');self.path=self.temp.name+'/fixture.sock'
        self.server=await asyncio.start_unix_server(self.handle,path=self.path,limit=280001)
        self.addAsyncCleanup(self.finish)
        self.reader=AccountSocketReader(self.b,self.path,allow_account_read=True,opener=asyncio.open_unix_connection)
        self.binding=AccountReadBinding(self.reader,lambda:self.b,lambda:self.g,self.client,'UTC',allow_account_read=True,now=lambda:self.now)
    async def finish(self):
        self.server.close();await self.server.wait_closed();self.temp.cleanup()
    async def legacy(self,r,w):
        self.legacy_calls+=1
        try:req=await read_frame(r);await send_frame(w,{'schemaVersion':req['schemaVersion'],'status':'legacy-fixture'} if req['schemaVersion'] in (1,2) else unavailable())
        except Exception:pass
        finally:w.close();await w.wait_closed()
    @asynccontextmanager
    async def provider(self,b):
        assert b==self.b;self.provider_starts+=1
        s=self.f.new();t=AccountTools(s,lambda:self.f.grant,allow_account_read=True);outer=self
        class P:
            async def list_tools(self):
                names=[CATALOG_TOOL,CURRENT_TOOL]+(['fixture.write'] if outer.bad_catalog else [])
                return types.SimpleNamespace(tools=[types.SimpleNamespace(name=n,annotations=types.SimpleNamespace(read_only_hint=True,destructive_hint=False)) for n in names])
            async def call_tool(self,name,args):
                if name==CATALOG_TOOL:assert args=={};out=t.catalog()
                else:assert name==CURRENT_TOOL and set(args)=={'catalog_ref','list_alias'};out=t.current(args['catalog_ref'],args['list_alias'])
                return types.SimpleNamespace(is_error=False,content=[types.SimpleNamespace(type='text',text=json.dumps(out))])
        try:yield P()
        finally:t.close()
    async def handle(self,r,w):
        await dispatch(r,w,allowed_uid=123,legacy_handler=self.legacy,allow_account_read=self.allow,
                       load_binding=lambda:self.b,open_account_provider=self.provider,peer=lambda _:self.peer)
    async def send(self,req):
        r,w=await asyncio.open_unix_connection(self.path)
        try:await send_frame(w,req);return await read_frame(r)
        finally:w.close();await w.wait_closed()
    async def test_full_owner_ui_projection_catalog_then_one_list_each_no_eager_read(self):
        cat=await self.binding.catalog();self.assertEqual(cat['kind'],'owner-private-reminders-catalog');self.assertEqual(len(cat['lists']),2)
        self.assertNotIn('catalogRef',cat);self.assertEqual(self.f.provider.read_calls,[]);self.assertEqual(self.f.provider.catalog_calls,1)
        lid=self.f.alias();out=await self.binding.current(lid);self.assertEqual(out['status'],'ready');self.assertEqual(out['listAlias'],lid);self.assertEqual(out['day'],'2026-12-26');self.assertEqual(out['timeZone'],'UTC');self.assertEqual(out['currentRecords']['occurrence_coverage'],'unknown');self.assertEqual(self.f.provider.read_calls,['a-fixture']);self.assertEqual(self.f.provider.catalog_calls,2)
        out=await self.binding.current(self.f.alias(1));self.assertEqual(out['status'],'ready');self.assertEqual(self.f.provider.read_calls,['a-fixture','b-fixture']);self.assertEqual(self.provider_starts,3);self.assertEqual(self.legacy_calls,0)
    async def test_default_off_legacy_unchanged_and_no_provider(self):
        self.allow=False
        self.assertEqual(await self.send({'schemaVersion':1,'op':'legacy-fixture'}),{'schemaVersion':1,'status':'legacy-fixture'})
        self.assertEqual(await self.binding.catalog(),unavailable());self.assertEqual(self.legacy_calls,2);self.assertEqual(self.provider_starts,0)
        self.assertEqual(await AccountReadBinding().catalog(),unavailable())
    async def test_v3_enabled_still_delegates_exact_v1_v2(self):
        for v in (1,2):self.assertEqual(await self.send({'schemaVersion':v,'op':'legacy-fixture'}),{'schemaVersion':v,'status':'legacy-fixture'})
        self.assertEqual(self.provider_starts,0);self.assertEqual(self.legacy_calls,2)
    async def test_wrong_grant_owner_client_revision_scope_session_before_socket(self):
        original=self.g
        for bad in (dict(owner_ref='x'*32),dict(client_ref='x'*32),dict(revision='x'*32),dict(verified=False),dict(scopes=frozenset({BASE_SCOPE})),dict(scopes=frozenset({BASE_SCOPE,READ_SCOPE,'reminders.write'}))):
            self.g=dataclasses.replace(original,**bad);self.assertEqual(await self.binding.catalog(),unavailable())
        self.assertEqual(self.provider_starts,0);self.assertEqual(self.legacy_calls,0)
    async def test_wrong_kernel_peer_or_binding_before_provider(self):
        self.peer=999;self.assertEqual(await self.binding.catalog(),unavailable());self.assertEqual(self.provider_starts,0)
        self.peer=123;self.assertEqual(await self.send({'schemaVersion':3,'op':'catalog','bindingRef':'x'*32}),unavailable());self.assertEqual(self.provider_starts,0)
        self.assertEqual(await self.send({'schemaVersion':3,'op':'catalog','bindingRef':self.b.binding_ref,'scope':['*']}),unavailable());self.assertEqual(self.provider_starts,0)
    async def test_current_alias_rediscovery_deleted_or_missing_no_task_read(self):
        lid=self.f.alias();cat=await self.binding.catalog();self.assertTrue(any(r['listAlias']==lid for r in cat['lists']))
        self.f.provider.models[0]=f.lst('recreated','Same title')
        self.assertEqual(await self.binding.current(lid),unavailable());self.assertEqual(self.f.provider.read_calls,[])
    async def test_provider_fails_no_retry_legacy_or_other_list(self):
        self.f.provider.failure=True;self.assertEqual(await self.binding.current(self.f.alias()),unavailable());self.assertEqual(self.f.provider.read_calls,['a-fixture']);self.assertEqual(self.provider_starts,1);self.assertEqual(self.legacy_calls,0)
    async def test_catalogue_mismatched_extra_tool_denied(self):
        self.bad_catalog=True;self.assertEqual(await self.binding.catalog(),unavailable());self.assertEqual(self.f.provider.catalog_calls,0)
    async def test_revocation_during_current_discards_result(self):
        self.f.provider.after_read=lambda:setattr(self,'b',dataclasses.replace(self.b,active=False))
        self.assertEqual(await self.binding.current(self.f.alias()),unavailable());self.assertEqual(self.f.provider.read_calls,['a-fixture']);self.assertEqual(await self.binding.catalog(),unavailable());self.assertEqual(self.provider_starts,1)
if __name__=='__main__':unittest.main(verbosity=2)
