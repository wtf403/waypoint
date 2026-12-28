import asyncio,json,os,tempfile,unittest
from pathlib import Path
from contextlib import asynccontextmanager
from unittest.mock import patch
from mcp.types import Tool,ToolAnnotations,ListToolsResult,CallToolResult,TextContent
from selected_socket_bridge import handle
from reminders_socket_wire import V,MAX_FRAME,write_frame,read_frame
from reminders_socket import SelectedSocketReader,connect_selected
import reminders_socket
from server import build
import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

A="list-"+"a"*64;B="list-"+"b"*64;OUT="list-"+"f"*64
S=(A,B)
def result(x):return CallToolResult(content=[TextContent(type="text",text=json.dumps(x))])
def task(n,lid):return {"id":"task-"+str(n)*64,"list_id":lid,"title":"Fictional item "+str(n),"due_date":None,"completed":False,"completed_at":None,"parent_id":None}
class Fake:
    def __init__(self):
        self.calls=[];self.starts=0;self.fail=False;self.over=False;self.wrong=False;self.revoked=False;self.scope=S
    async def list_tools(self):
        self.calls.append("catalog")
        return ListToolsResult(tools=[Tool(name=n,description="Fictional",inputSchema={"type":"object"},annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False)) for n in ("reminders.list_lists","reminders.list_tasks")])
    async def call_tool(self,n,args):
        self.calls.append((n,args))
        if n=="reminders.list_lists":
            ids=(OUT,) if self.wrong else self.scope
            return result({"source":"pyicloud-owner-selected","schema_version":1,"status":"selected-binding","items":[{"id":x,"title":"Fictional list"} for x in ids]})
        if self.fail:raise RuntimeError("fictional failure")
        lid=args["list_id"]
        rows=[task(1 if lid==A else 2,lid)]
        if self.over:rows=rows*201
        return result({"source":"pyicloud-owner-selected","schema_version":1,"list_id":lid,"hierarchy":"verified-bounded-snapshot","items":rows})
    @asynccontextmanager
    async def open(self):
        self.starts+=1;yield self
    def load(self):
        if self.revoked:raise ValueError("fixture revoked")
        return self.scope,b"synthetic-epoch"

class Test(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=str(Path(self.tmp.name).resolve()/"fixture.sock")
        self.fake=Fake();self.server=None
    async def start(self,uid=None):
        peer=os.getuid() if uid is None else uid
        async def on(r,w):
            await asyncio.wait_for(handle(r,w,allowed_uid=peer,load_scope=self.fake.load,open_provider=self.fake.open),5)
        self.server=await asyncio.start_unix_server(on,path=self.path,limit=MAX_FRAME+1)
    async def asyncTearDown(self):
        if self.server:self.server.close();await self.server.wait_closed()
        self.tmp.cleanup()
    async def raw(self):return await asyncio.open_unix_connection(self.path,limit=MAX_FRAME+1)
    async def open(self,r,w,selected=S):
        await write_frame(w,{"schemaVersion":V,"op":"open","scope":list(selected)})
        return await read_frame(r)
    async def test_kernel_unauthorized_peer_before_provider(self):
        await self.start(os.getuid()+1);r,w=await self.raw()
        self.assertEqual(await r.read(),b"");self.assertEqual(self.fake.starts,0);w.close();await w.wait_closed()
    async def test_scope_mismatch_before_provider(self):
        await self.start();r,w=await self.raw()
        self.assertEqual((await self.open(r,w,(OUT,)))["status"],"unavailable")
        self.assertEqual(self.fake.starts,0);w.close();await w.wait_closed()
    async def test_unselected_list_never_reaches_provider(self):
        await self.start();r,w=await self.raw();self.assertEqual((await self.open(r,w))["status"],"ready")
        await write_frame(w,{"schemaVersion":V,"op":"list_tasks","listId":OUT})
        self.assertEqual((await read_frame(r))["status"],"unavailable")
        self.assertEqual(self.fake.calls,["catalog",("reminders.list_lists",{})]);w.close();await w.wait_closed()
    async def test_malformed_duplicate_fields_before_provider(self):
        await self.start();r,w=await self.raw();w.write(b'{"schemaVersion":1,"op":"open","op":"other","scope":[]}\n');await w.drain()
        self.assertEqual((await read_frame(r))["status"],"unavailable");self.assertEqual(self.fake.starts,0);w.close();await w.wait_closed()
    async def test_duplicate_list_call_denied_before_second_read(self):
        await self.start();r,w=await self.raw();self.assertEqual((await self.open(r,w))["status"],"ready")
        req={"schemaVersion":V,"op":"list_tasks","listId":A}
        await write_frame(w,req);self.assertEqual((await read_frame(r))["status"],"ready")
        await write_frame(w,req);self.assertEqual((await read_frame(r))["status"],"unavailable")
        self.assertEqual(self.fake.calls.count(("reminders.list_tasks",{"list_id":A})),1);w.close();await w.wait_closed()
    async def test_bounded_request(self):
        await self.start();r,w=await self.raw();w.write(b"x"*(MAX_FRAME+4)+b"\n");await w.drain()
        self.assertEqual((await read_frame(r))["status"],"unavailable")
        self.assertEqual(self.fake.starts,0);w.close();await w.wait_closed()
    async def test_bounded_response(self):
        await self.start();self.fake.over=True
        reader=SelectedSocketReader(S,"UTC",socket_path=self.path)
        self.assertIsNone(await reader.read())
        self.assertEqual(self.fake.calls[-1],("reminders.list_tasks",{"list_id":A}))
    async def test_provider_failure_generic(self):
        await self.start();self.fake.fail=True
        reader=SelectedSocketReader(S,"UTC",socket_path=self.path)
        self.assertIsNone(await reader.read());self.assertEqual(self.fake.starts,1)
    async def test_mismatched_live_binding_before_tasks(self):
        await self.start();self.fake.wrong=True
        self.assertIsNone(await SelectedSocketReader(S,"UTC",socket_path=self.path).read())
        self.assertEqual(self.fake.calls,["catalog",("reminders.list_lists",{})])
    async def test_revocation_race_denied_before_task(self):
        await self.start();r,w=await self.raw();self.assertEqual((await self.open(r,w))["status"],"ready")
        self.fake.revoked=True;await write_frame(w,{"schemaVersion":V,"op":"list_tasks","listId":A})
        self.assertEqual((await read_frame(r))["status"],"unavailable")
        self.assertEqual(self.fake.calls,["catalog",("reminders.list_lists",{})]);w.close();await w.wait_closed()
    async def test_exact_reader_real_mcp_projection(self):
        await self.start();reader=SelectedSocketReader(S,"UTC",socket_path=self.path)
        value=await reader.read();self.assertIsNotNone(value)
        self.assertEqual(len(value.rows),2);self.assertEqual(value.scope,S);self.assertEqual(value.tree["kind"],"verified-selected-list-graph")
        self.assertEqual(self.fake.calls,["catalog",("reminders.list_lists",{}),("reminders.list_tasks",{"list_id":A}),("reminders.list_tasks",{"list_id":B})])
    async def test_actual_protected_runtime_exact_scope_no_writes(self):
        await self.start();token="fixture_"+"x"*43;url="http://127.0.0.1:31121/life-os/mcp"
        with patch.object(reminders_socket,"FIXED_SOCKET",self.path):
            app=build(token.encode(),authorized_reminders_socket=True,selected_reminders_scope=S)
            inner=app.app
            async with inner.router.lifespan_context(inner):
                async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app),trust_env=False) as anon:
                    self.assertEqual((await anon.get(url)).status_code,401)
                async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app),trust_env=False,headers={"Authorization":"Bearer "+token}) as client:
                    async with streamable_http_client(url,http_client=client) as (rx,tx):
                        async with ClientSession(rx,tx) as session:
                            await session.initialize()
                            names={t.name for t in (await session.list_tools()).tools}
                            # Final private ABI advertises the owner-read catalog only;
                            # separately scoped legacy writes are hidden, not merely rejected.
                            self.assertEqual(names,{"life_os.open","life_os.read","memory.metadata_list","waypoint.progress","waypoint.widget_stats"})
                            for view in ("today","goals","calendar"):
                                v=(await session.call_tool("life_os.read",{"view":view})).structured_content
                                self.assertEqual(v,{"status":"disconnected","view":view})
                            self.assertEqual(json.loads((await session.call_tool("memory.metadata_list",{})).content[0].text),{"state":"disconnected"})
                            self.assertEqual((await session.call_tool("waypoint.progress",{})).structured_content,{"status":"disconnected"})
                            self.assertEqual(self.fake.starts,0)
                            r=await session.call_tool("life_os.read",{"view":"tasks"});value=r.structured_content
                            self.assertEqual(value["items"]["status"],"ready");self.assertEqual(value["items"]["coverage"],"unknown")
                            self.assertEqual(value["aggregate"],{"status":"unavailable"});self.assertNotIn("habitHistory",value)
                            self.assertTrue((await session.call_tool("waypoint.habit_complete",{"habit_id":"x","day":"2026-12-26","done":True,"expected_version":1})).is_error)
        self.assertEqual(self.fake.starts,1)

if __name__=="__main__":unittest.main()
