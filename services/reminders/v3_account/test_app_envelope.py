"""Actual pinned MCP SDK envelope test with fictional local Unix & provider.
No actual account, credentials, user data, provider startup or deployed routes.
"""
import dataclasses,json,os,pathlib,unittest
from unittest.mock import AsyncMock,patch
from mcp.server import MCPServer
from .binding import AccountReadBinding,register_account_tools,UI_CATALOG,UI_CURRENT,BASE_SCOPE,READ_SCOPE
from . import test_integration as wire_fixture

class Tests(unittest.IsolatedAsyncioTestCase):
 async def asyncSetUp(self):
  self.f=wire_fixture.Tests('test_default_off_legacy_unchanged_and_no_provider');await self.f.asyncSetUp()
  self.addAsyncCleanup(self.f.finish)
  self.binding=self.f.binding
  self.server=MCPServer('fictional-reminders-app')
  self.assertTrue(register_account_tools(self.server,self.binding))
 def shape(self,out,status):
  self.assertEqual(out['content'],[])
  self.assertEqual(out['structuredContent'],{'status':status})
  self.assertFalse(out['isError'])
  self.assertEqual(out['resultType'],'complete')
  expected={'content','structuredContent','isError','resultType'}|({'_meta'} if status=='ready' else set())
  self.assertEqual(set(out),expected)
  if status=='ready':self.assertEqual(set(out['_meta']),{'remindersAccountV3'})
 async def call(self,name,args):
  return (await self.server.call_tool(name,args)).model_dump(by_alias=True,exclude_none=True)
 async def test_pinned_sdk_tool_schema_and_app_only_private_envelopes(self):
  tools={t.name:t.model_dump(by_alias=True,exclude_none=True) for t in await self.server.list_tools()}
  self.assertEqual(set(tools),{UI_CATALOG,UI_CURRENT})
  for t in tools.values():
   self.assertEqual(t['_meta']['ui'],{'visibility':['app']});self.assertEqual(t['_meta']['securitySchemes'],[{'type':'oauth2','scopes':[BASE_SCOPE,READ_SCOPE]}])
   self.assertTrue(t['annotations']['readOnlyHint']);self.assertFalse(t['annotations']['destructiveHint'])
   self.assertEqual(set(t['outputSchema']['properties']),{'status'})
   self.assertEqual(t['outputSchema']['properties']['status']['enum'],['ready','unavailable'])
   self.assertFalse(t['outputSchema']['additionalProperties'])
  self.assertEqual(tools[UI_CATALOG]['inputSchema']['properties'],{})
  self.assertEqual(set(tools[UI_CURRENT]['inputSchema']['properties']),{'list_alias'})
  cat=await self.call(UI_CATALOG,{})
  self.shape(cat,'ready')
  self.assertEqual(self.f.f.provider.read_calls,[])
  catwire=cat['_meta']['remindersAccountV3']
  self.assertEqual(catwire['kind'],'owner-private-reminders-catalog')
  self.assertEqual(len(catwire['lists']),2);self.assertNotIn('Shared secret',json.dumps(catwire))
  data=await self.call(UI_CURRENT,{'list_alias':self.f.f.alias()})
  self.shape(data,'ready')
  wire=data['_meta']['remindersAccountV3']
  self.assertEqual(wire['kind'],'owner-private-reminders-current-list')
  self.assertEqual(wire['currentRecords']['items'][0]['title'],'Fixture reminder')
  self.assertEqual(wire['currentRecords']['occurrence_coverage'],'unknown')
  self.assertEqual(self.f.f.provider.read_calls,['a-fixture'])
  private=json.dumps(wire)
  for secret in ('Fixture reminder',self.f.f.alias()):
   self.assertIn(secret,private);self.assertNotIn(secret,json.dumps({k:v for k,v in data.items() if k!='_meta'}))
  self.f.g=dataclasses.replace(self.f.g,verified=False)
  denied=await self.call(UI_CATALOG,{})
  self.shape(denied,'unavailable')
  f=os.environ.get('WAYPOINT_FICTIONAL_APP_RESULT')
  if f:pathlib.Path(f).write_text(json.dumps({'catalog':cat,'current':data,'unavailable':denied},indent=2,ensure_ascii=True)+'\n')
 async def test_wrong_owner_scope_or_client_no_metadata_before_provider(self):
  original=self.f.g
  for bad in (dict(owner_ref='x'*32),dict(client_ref='x'*32),dict(revision='x'*32),dict(session_ref='x'),dict(verified=False),dict(scopes=frozenset({BASE_SCOPE})),dict(expires_at=self.f.now.timestamp())):
   self.f.g=dataclasses.replace(original,**bad)
   self.shape(await self.call(UI_CATALOG,{}),'unavailable')
  self.assertEqual(self.f.provider_starts,0)
 async def test_revoked_during_read_discards_private_result(self):
  self.f.f.provider.after_read=lambda:setattr(self.f,'b',dataclasses.replace(self.f.b,active=False))
  self.shape(await self.call(UI_CURRENT,{'list_alias':self.f.f.alias()}),'unavailable')
  self.shape(await self.call(UI_CATALOG,{}),'unavailable')
  self.assertEqual(self.f.f.provider.read_calls,['a-fixture'])
 async def test_boundary_strict_optional_extra_and_foreign_wire_denied(self):
  good=await self.binding.current(self.f.f.alias())
  for bad in (good|{'rawProvider':'private unwanted'},good|{'day':'2026-12-27'},good|{'timeZone':'Europe/Moscow'},good|{'listAlias':'list-'+'a'*64},good|{'expiresInMs':0}):
   with patch.object(self.binding,'_read',new=AsyncMock(return_value=bad)):
    self.shape(await self.call(UI_CURRENT,{'list_alias':self.f.f.alias()}),'unavailable')
  with patch.object(self.binding,'_read',new=AsyncMock(side_effect=RuntimeError('private raw provider failure'))):
   self.shape(await self.call(UI_CATALOG,{}),'unavailable')
 async def test_scope_context_drift_between_internal_result_and_host_denied(self):
  good=await self.binding.catalog()
  async def returned(*_):
   self.f.g=dataclasses.replace(self.f.g,session_ref='z'*32)
   return good
  with patch.object(self.binding,'_read',side_effect=returned):
   self.shape(await self.call(UI_CATALOG,{}),'unavailable')
 async def test_default_off_unadvertised_and_no_provider(self):
  s=MCPServer('fictional-inert')
  self.assertFalse(register_account_tools(s,AccountReadBinding()))
  self.assertEqual(await s.list_tools(),[])
  self.assertEqual(self.f.provider_starts,0)
if __name__=='__main__':unittest.main(verbosity=2)
