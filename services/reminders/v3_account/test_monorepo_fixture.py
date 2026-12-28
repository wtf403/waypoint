"""Self-contained CI fixture: actual MCP SDK + parked V3 + fictional Unix provider.

The separately reviewed external provider integration tests remain in this source
slice, but generic monorepo CI does not fetch, import or start that provider.
Only these exact fabricated in-memory catalogue/record responses are available.
"""
import asyncio, dataclasses, json, os, pathlib, tempfile, types, unittest
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from mcp.server import MCPServer
from .binding import AccountReadBinding, VerifiedOwnerReadContext, BASE_SCOPE, READ_SCOPE, UI_CATALOG, UI_CURRENT, register_account_tools
from .transport import BoundAccountConsent, AccountSocketReader, dispatch, CATALOG_TOOL, CURRENT_TOOL
from .wire import read_frame, send_frame

LIST = 'list-' + '1' * 64
OTHER = 'list-' + '2' * 64
TASK = 'task-' + '3' * 64
REF = 'fictional-catalog-' + 'x' * 32
DAY = '2026-12-26'
CAT = {'schemaVersion': 3, 'status': 'ready', 'kind': 'owner-private-reminders-catalog', 'coverage': 'unknown',
       'catalogRef': REF, 'expiresInMs': 60000, 'lists': [{'listAlias': LIST, 'title': 'Fictional private list'}, {'listAlias': OTHER, 'title': 'Fictional second list'}]}
DETAIL = {'schemaVersion': 3, 'status': 'ready', 'kind': 'owner-private-reminders-current-list', 'catalogRef': REF,
          'listAlias': LIST, 'expiresInMs': 60000, 'currentRecords': {'schema_version': 2, 'status': 'ready',
          'observation': 'current-provider-records', 'coverage': 'unknown', 'occurrence_coverage': 'unknown',
          'items': [{'id': TASK, 'list_id': LIST, 'title': 'Fictional private reminder', 'due_date': DAY,
                     'completed': False, 'completed_at': None, 'parent_id': None,
                     'recurrence': {'kind': 'linked-rule', 'frequency': 'weekly', 'interval': 1},
                     'due_source': 'provider-record', 'completion_source': 'provider-record-only'}]}}

class Tests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.now = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)
        self.consent = BoundAccountConsent('b'*32, 'o'*32, 'a'*32, 'r'*32, active=True, all_private_read=True, shared_discovery_acknowledged=True)
        self.context = VerifiedOwnerReadContext('o'*32, 'a'*32, 'r'*32, 's'*32, 'c'*32, self.now.timestamp()+90,
                                                scopes=frozenset({BASE_SCOPE, READ_SCOPE}), verified=True)
        self.calls = []; self.revoke = False; self.enabled = True
        self.temp = tempfile.TemporaryDirectory(prefix='waypoint-v3-ci.'); self.addCleanup(self.temp.cleanup)
        self.path = str(pathlib.Path(self.temp.name)/'fixture.sock')
        self.socket = await asyncio.start_unix_server(self.handle, path=self.path, limit=280001)
        self.addAsyncCleanup(self.close_socket)
        reader = AccountSocketReader(self.consent, self.path, allow_account_read=True, opener=asyncio.open_unix_connection)
        self.binding = AccountReadBinding(reader, lambda: self.consent, lambda: self.context, 'c'*32, 'UTC',
                                          allow_account_read=True, now=lambda: self.now)
        self.mcp = MCPServer('fictional-waypoint-v3-ci')
        self.assertTrue(register_account_tools(self.mcp, self.binding))

    async def close_socket(self):
        self.socket.close(); await self.socket.wait_closed()

    @asynccontextmanager
    async def provider(self, bound):
        assert bound == self.consent
        outer = self
        class FakeProvider:
            async def list_tools(self):
                return types.SimpleNamespace(tools=[types.SimpleNamespace(name=n, annotations=types.SimpleNamespace(read_only_hint=True, destructive_hint=False)) for n in (CATALOG_TOOL, CURRENT_TOOL)])
            async def call_tool(self, name, args):
                outer.calls.append(name)
                if name == CATALOG_TOOL:
                    assert args == {}; data = CAT
                else:
                    assert name == CURRENT_TOOL and args == {'catalog_ref': REF, 'list_alias': LIST}; data = DETAIL
                    if outer.revoke: outer.consent = dataclasses.replace(outer.consent, active=False)
                return types.SimpleNamespace(is_error=False, content=[types.SimpleNamespace(type='text', text=json.dumps(data))])
        yield FakeProvider()

    async def legacy(self, reader, writer):
        self.calls.append('legacy-fixture')
        try:
            req = await read_frame(reader); await send_frame(writer, {'schemaVersion': req['schemaVersion'], 'status': 'fictional-legacy'})
        finally:
            writer.close(); await writer.wait_closed()

    async def handle(self, reader, writer):
        await dispatch(reader, writer, allowed_uid=42, peer=lambda _: 42, legacy_handler=self.legacy,
                       allow_account_read=self.enabled, load_binding=lambda: self.consent, open_account_provider=self.provider)

    async def call(self, name, arguments):
        return (await self.mcp.call_tool(name, arguments)).model_dump(by_alias=True, exclude_none=True)

    def shape(self, result, status):
        self.assertEqual(result['content'], [])
        self.assertEqual(result['structuredContent'], {'status': status})
        self.assertEqual(result['resultType'], 'complete'); self.assertIs(result['isError'], False)
        self.assertEqual(set(result), {'content', 'structuredContent', 'resultType', 'isError'} | ({'_meta'} if status == 'ready' else set()))
        if status == 'ready': self.assertEqual(set(result['_meta']), {'remindersAccountV3'})

    async def test_complete_private_sdk_and_cross_fixture(self):
        tools = await self.mcp.list_tools()
        for tool in tools:
            t = tool.model_dump(by_alias=True, exclude_none=True)
            self.assertEqual(t['_meta']['ui'], {'visibility': ['app']})
            self.assertEqual(t['_meta']['securitySchemes'], [{'type': 'oauth2', 'scopes': [BASE_SCOPE, READ_SCOPE]}])
            self.assertEqual(set(t['outputSchema']['properties']), {'status'})
        cat = await self.call(UI_CATALOG, {}); self.shape(cat, 'ready')
        self.assertEqual(self.calls, [CATALOG_TOOL]); self.assertNotIn(REF, json.dumps(cat))
        detail = await self.call(UI_CURRENT, {'list_alias': LIST}); self.shape(detail, 'ready')
        self.assertEqual(self.calls, [CATALOG_TOOL, CATALOG_TOOL, CURRENT_TOOL])
        self.assertEqual(detail['_meta']['remindersAccountV3']['currentRecords']['items'][0]['title'], 'Fictional private reminder')
        for private in (LIST, TASK, 'Fictional private reminder'):
            self.assertNotIn(private, json.dumps({k:v for k,v in detail.items() if k!='_meta'}))
        self.context = dataclasses.replace(self.context, verified=False)
        unavailable = await self.call(UI_CATALOG, {}); self.shape(unavailable, 'unavailable')
        if out := os.environ.get('WAYPOINT_FICTIONAL_APP_RESULT'):
            pathlib.Path(out).write_text(json.dumps({'catalog': cat, 'current': detail, 'unavailable': unavailable})+'\n')

    async def test_default_off_and_revocation(self):
        disconnected = MCPServer('fictional-inert')
        self.assertFalse(register_account_tools(disconnected, AccountReadBinding()))
        self.assertEqual(await disconnected.list_tools(), [])
        self.assertEqual(self.calls, [])
        self.revoke = True
        self.shape(await self.call(UI_CURRENT, {'list_alias': LIST}), 'unavailable')
        self.shape(await self.call(UI_CATALOG, {}), 'unavailable')
        self.assertEqual(self.calls, [CATALOG_TOOL, CURRENT_TOOL])

    async def test_legacy_dispatch_unchanged(self):
        for enabled in (False, True):
            self.enabled = enabled
            r,w = await asyncio.open_unix_connection(self.path, limit=280001)
            try:
                await send_frame(w, {'schemaVersion':2})
                self.assertEqual(await read_frame(r), {'schemaVersion':2, 'status':'fictional-legacy'})
            finally:
                w.close(); await w.wait_closed()
        self.assertEqual(self.calls, ['legacy-fixture', 'legacy-fixture'])
