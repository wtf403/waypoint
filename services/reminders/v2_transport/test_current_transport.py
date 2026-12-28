"""Parked v2 transport: exact SDK types, fictional local Unix peers only.

No real socket path/configured_scope(), provider process, account, key or
credentials. Linux exercises kernel peer credentials. Other fixture platforms
inject a fictional peer UID solely through the test harness.
"""
import asyncio
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import socket
import tempfile
from unittest.mock import patch
import unittest

from mcp.types import Tool, ToolAnnotations, ListToolsResult, CallToolResult, TextContent
import selected_socket_bridge as bridge
from reminders_socket import SelectedSocketReader, connect_current_selected
from reminders_socket_wire import (V, CURRENT_V, MAX_FRAME, BridgeUnavailable, read_frame, write_frame, result_payload)
from current_records_binding import CurrentSelectedListReader

A="list-"+"a"*64; B="list-"+"b"*64; OUT="list-"+"f"*64; S=(A,B)
def alias(n): return "task-"+format(n,"064x")
def result(value): return CallToolResult(content=[TextContent(type="text",text=json.dumps(value))])
def task(n,lid):
    return {"id":alias(n),"list_id":lid,"title":"Fictional item "+str(n),"due_date":"2042-05-04",
            "completed":False,"completed_at":None,"parent_id":None}

class FixtureProvider:
    def __init__(self, *, current=False):
        self.current=current; self.starts=0; self.calls=[]; self.bad_catalog=False; self.failure=None; self.foreign=False
    async def list_tools(self):
        self.calls.append("catalog")
        names=["reminders.list_lists","reminders.list_tasks"]
        if self.current and not self.bad_catalog:names.append("reminders.list_current_records")
        return ListToolsResult(tools=[Tool(name=n,description="Fictional",inputSchema={"type":"object"},
            annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False)) for n in names])
    async def call_tool(self,n,args):
        self.calls.append((n,args))
        if n=="reminders.list_lists":
            return result({"source":"pyicloud-owner-selected","schema_version":1,"status":"selected-binding",
                           "items":[{"id":x,"title":"Fictional list"} for x in S]})
        if self.failure=="unavailable":
            return result({"source":"pyicloud-owner-selected","status":"unavailable"})
        lid=args["list_id"];row=task(1 if lid==A else 2,OUT if self.foreign else lid)
        if self.current:
            assert n=="reminders.list_current_records"
            row.update({"recurrence":{"kind":"linked-rule","frequency":"weekly","interval":2},
                        "due_source":"provider-record","completion_source":"provider-record-only"})
            if self.failure=="bad-date":row["due_date"]="2042-02-30"
            return result({"source":"pyicloud-owner-selected","schema_version":2,"list_id":lid,
                           "status":"ready","observation":"current-provider-records","coverage":"unknown",
                           "occurrence_coverage":"unknown","items":[row]})
        assert n=="reminders.list_tasks"
        return result({"source":"pyicloud-owner-selected","schema_version":1,"list_id":lid,
                       "hierarchy":"verified-bounded-snapshot","items":[row]})
    @asynccontextmanager
    async def open(self):
        self.starts+=1
        yield self

class TransportTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=str(Path(self.tmp.name).resolve()/"fictional.sock")
        self.old=FixtureProvider();self.current=FixtureProvider(current=True)
        self.server=None;self.tasks=set();self.revoked=False
        if not hasattr(socket,"SO_PEERCRED"):
            mocked=patch.object(bridge,"peer_uid",return_value=os.getuid())
            mocked.start();self.addCleanup(mocked.stop)
    def load_scope(self):
        if self.revoked:raise ValueError("Fictional revoked scope")
        return S,b"fictional-epoch"
    async def start(self,enable=False,uid=None):
        async def on(r,w):
            await asyncio.wait_for(bridge.handle(r,w,allowed_uid=os.getuid() if uid is None else uid,
                load_scope=self.load_scope,open_provider=self.old.open,
                open_current_provider=self.current.open if enable else None),5)
        def client(r,w):
            task=asyncio.create_task(on(r,w));self.tasks.add(task);task.add_done_callback(self.tasks.discard)
        self.server=await asyncio.start_unix_server(client,path=self.path,limit=MAX_FRAME+1)
    async def asyncTearDown(self):
        if self.server:self.server.close();await self.server.wait_closed()
        if self.tasks:await asyncio.wait_for(asyncio.gather(*tuple(self.tasks),return_exceptions=True),6)
        self.tmp.cleanup()
    async def raw(self, version=CURRENT_V, scope=S):
        r,w=await asyncio.open_unix_connection(self.path,limit=MAX_FRAME+1)
        await write_frame(w,{"schemaVersion":version,"op":"open_current" if version==CURRENT_V else "open","scope":list(scope)})
        return r,w
    async def close(self,w):w.close();await w.wait_closed()
    async def test_v1_reader_unchanged_even_with_explicit_fixture_v2_enabled(self):
        await self.start(enable=True)
        old=await SelectedSocketReader(S,"UTC",socket_path=self.path).read()
        self.assertIsNotNone(old);self.assertEqual(len(old.rows),2)
        self.assertEqual(self.old.calls,["catalog",("reminders.list_lists",{}),
            ("reminders.list_tasks",{"list_id":A}),("reminders.list_tasks",{"list_id":B})])
        self.assertEqual(self.current.starts,0)
    async def test_default_v2_denied_without_v1_fallback(self):
        await self.start()
        with self.assertRaises(BridgeUnavailable) as err:
            async with connect_current_selected(self.path,S):self.fail("Default must never allow v2")
        self.assertIsNone(err.exception.stage)
        self.assertEqual((self.old.starts,self.current.starts),(0,0))
    async def test_explicit_v2_reader_current_records_only(self):
        await self.start(enable=True)
        async with connect_current_selected(self.path,S) as session:
            current=await CurrentSelectedListReader(session,S,"UTC").read()
        self.assertIsNotNone(current);self.assertEqual(len(current.rows),2)
        self.assertEqual(current.tree["coverage"],"unknown")
        self.assertEqual(current.tree["occurrenceCoverage"],"unknown")
        self.assertEqual(current.rows[0]["recurrence"],{"kind":"linked-rule","frequency":"weekly","interval":2})
        self.assertEqual(self.old.starts,0)
        self.assertEqual(self.current.calls,["catalog",("reminders.list_lists",{}),
            ("reminders.list_current_records",{"list_id":A}),("reminders.list_current_records",{"list_id":B})])
    async def test_wrong_scope_denied_before_any_provider(self):
        await self.start(enable=True);r,w=await self.raw(scope=(OUT,))
        self.assertEqual(await read_frame(r),{"schemaVersion":CURRENT_V,"status":"unavailable"})
        await self.close(w);self.assertEqual((self.current.starts,self.old.starts),(0,0))
    async def test_foreign_list_never_gets_read(self):
        await self.start(enable=True);r,w=await self.raw()
        self.assertEqual((await read_frame(r))["status"],"ready")
        await write_frame(w,{"schemaVersion":CURRENT_V,"op":"list_current_records","listId":OUT})
        self.assertEqual(await read_frame(r),{"schemaVersion":CURRENT_V,"status":"unavailable","stage":"request_invalid"})
        await self.close(w);self.assertEqual(self.current.calls,["catalog",("reminders.list_lists",{})])
    async def test_revocation_after_open_before_read(self):
        await self.start(enable=True);r,w=await self.raw()
        self.assertEqual((await read_frame(r))["status"],"ready");self.revoked=True
        await write_frame(w,{"schemaVersion":CURRENT_V,"op":"list_current_records","listId":A})
        self.assertEqual((await read_frame(r))["stage"],"consent_changed")
        self.assertEqual(self.current.calls,["catalog",("reminders.list_lists",{})]);await self.close(w)
    async def test_safe_failure_stage_only_for_explicit_provider_denial(self):
        self.current.failure="unavailable";await self.start(enable=True)
        async with connect_current_selected(self.path,S) as session:
            with self.assertRaises(BridgeUnavailable) as err:
                await session.call_tool("reminders.list_current_records",{"list_id":A})
            self.assertEqual(err.exception.stage,"provider_task")
            self.assertNotIn("Fictional",str(err.exception))
        self.assertEqual(self.old.starts,0)
    async def test_malformed_current_record_fails_closed(self):
        self.current.failure="bad-date";await self.start(enable=True)
        async with connect_current_selected(self.path,S) as session:
            with self.assertRaises(BridgeUnavailable) as err:
                await session.call_tool("reminders.list_current_records",{"list_id":A})
            self.assertEqual(err.exception.stage,"provider_task_result")
    async def test_wrong_peer_denied_before_provider(self):
        await self.start(enable=True,uid=os.getuid()+1)
        r,w=await asyncio.open_unix_connection(self.path,limit=MAX_FRAME+1)
        self.assertEqual(await r.read(),b"");await self.close(w)
        self.assertEqual((self.old.starts,self.current.starts),(0,0))
    async def test_bad_current_catalog_denied_before_list_read(self):
        self.current.bad_catalog=True;await self.start(enable=True)
        with self.assertRaises(BridgeUnavailable) as err:
            async with connect_current_selected(self.path,S):self.fail("Bad catalog must fail")
        self.assertEqual(err.exception.stage,"provider_catalog")
        self.assertEqual(self.current.calls,["catalog"])

if __name__=="__main__":unittest.main()
