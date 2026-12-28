"""Actual reviewed adapter + fictional provider/context, no real account."""
from dataclasses import replace
import asyncio,json,unittest
from composition import *
from test_calcom import Fake,GRANT,NOW,OWNER,success

APP=VerifiedRequest(OWNER,GRANT.revision,frozenset({APP_SCOPE}),True,True,True)
SELECTED=SelectedGrant(CONSENT,replace(GRANT,show_booking_titles=False),
                       ((81,"private@example.invalid"),),True)
class Fixture:
    def __init__(self):
        self.provider=Fake();self.ctx=APP;self.grant=SELECTED;self.current=True;self.enabled=True
    def policy(self):return Policy(self.enabled,lambda:self.ctx,lambda owner:self.grant if owner==OWNER else None,
        lambda g:self.current,self.provider.read,now=lambda:NOW,monotonic=lambda:self.provider.t)
    def read(self,owner=OWNER):return BoundCalendarBoard(self.policy()).read(owner)

class TestComposition(unittest.TestCase):
    def test_default_off_and_absent_policy_unchanged_catalog(self):
        f=Fixture();f.enabled=False;self.assertEqual(f.read(),(DISCONNECTED,None));self.assertEqual(f.provider.calls,[])
        async def check():
            from mcp.server.mcpserver import MCPServer
            s=MCPServer('calcom-inert')
            self.assertFalse(mount(s));self.assertFalse(mount(s,f.policy()));self.assertEqual(len(await s.list_tools()),0)
        asyncio.run(check())
    def test_grant_mismatch_no_calls(self):
        for g in (replace(SELECTED,compound_read_approved=False),replace(SELECTED,calendar_selection=()),
                  replace(SELECTED,provider=replace(SELECTED.provider,scopes=SCOPES|{'BOOKING_WRITE'})),
                  replace(SELECTED,provider=replace(SELECTED.provider,scopes=SCOPES-{'PROFILE_READ'})),
                  replace(SELECTED,provider=replace(SELECTED.provider,owner='different-owner')),
                  replace(SELECTED,provider=replace(SELECTED.provider,revision='other-revision')),
                  replace(SELECTED,calendar_selection=((82,'ambiguous,id'),))):
            f=Fixture();f.grant=g;result,private=f.read()
            self.assertEqual(result['connection'],'reauthorize');self.assertIsNone(private);self.assertEqual(f.provider.calls,[])
    def test_context_denial_no_reads(self):
        for ctx in (None,replace(APP,request_bound=False),replace(APP,app_only=False),replace(APP,verified_owner=False),
                    replace(APP,scopes=frozenset({'BOOKING_WRITE'})),replace(APP,scopes=frozenset({APP_SCOPE,'OTHER_SCOPE'})),replace(APP,owner='other')):
            f=Fixture();f.ctx=ctx;self.assertEqual(f.read(),(DISCONNECTED,None));self.assertEqual(f.provider.calls,[])
    def test_only_explicit_selection_and_no_title_default(self):
        f=Fixture();summary,board=f.read()
        self.assertEqual(summary['connection'],'connected')
        self.assertEqual(len(board['calendars']),1)
        self.assertEqual(board['calendars'][0]['label'],'Google calendar 1')
        q=[x[1] for x in f.provider.calls if x[0]=='/v2/calendars/busy-times'][0]
        self.assertEqual([v for k,v in q if k=='calendar'],['81,private@example.invalid'])
        self.assertTrue(all(r['title']=='Cal.com booking' for r in board['bookings']))
        serialized=json.dumps(board);self.assertNotIn('private@example.invalid',serialized);self.assertNotIn('credentialId',serialized)
        self.assertEqual([x[0] for x in f.provider.calls],['/v2/me','/v2/calendars','/v2/calendars/busy-times','/v2/bookings','/v2/schedules/default'])
    def test_missing_approved_selection_does_not_substitute(self):
        for g in (replace(SELECTED,calendar_selection=((99,'missing'),)),
                  replace(SELECTED,calendar_selection=((83,'notselected'),))):
            f=Fixture();f.grant=g;s,b=f.read()
            self.assertEqual(s['connection'],'reauthorize');self.assertIsNone(b)
            self.assertEqual([x[0] for x in f.provider.calls],['/v2/me','/v2/calendars'])
    def test_revocation_after_provider_call_discards_data(self):
        f=Fixture();f.provider.data['/v2/calendars/busy-times']=lambda:(setattr(f,'current',False) or success([]))
        s,b=f.read();self.assertEqual(s['connection'],'reauthorize');self.assertIsNone(b)
        self.assertEqual([x[0] for x in f.provider.calls],['/v2/me','/v2/calendars','/v2/calendars/busy-times'])
    def test_no_credential_or_context_in_tool_shape_and_actual_sdk(self):
        async def check():
            from mcp.server.mcpserver import MCPServer
            f=Fixture();server=MCPServer('calcom-fixture')
            self.assertTrue(mount(server,f.policy()));tools=await server.list_tools();self.assertEqual(len(tools),1)
            tool=tools[0].model_dump(by_alias=True,exclude_none=True)
            self.assertEqual(tool['name'],'waypoint.calendar_board');self.assertEqual(tool['inputSchema']['properties'],{})
            self.assertTrue(tool['annotations']['readOnlyHint']);self.assertEqual(tool['_meta']['ui']['visibility'],['app'])
            result=(await server.call_tool('waypoint.calendar_board',{})).model_dump(by_alias=True,exclude_none=True)
            self.assertEqual(result['structuredContent'],{'schemaVersion':1,'view':'calendar','connection':'connected'})
            self.assertNotIn('Fictional',json.dumps(result['content']))
            self.assertNotIn('private@example.invalid',json.dumps(result))
            self.assertEqual(len(result['_meta']['calendarBoard']['calendars']),1)
            f.ctx=replace(APP,app_only=False)
            denied=(await server.call_tool('waypoint.calendar_board',{})).model_dump(by_alias=True,exclude_none=True)
            self.assertEqual(denied['structuredContent']['connection'],'disconnected');self.assertNotIn('_meta',denied)
        asyncio.run(check())
if __name__=='__main__':unittest.main()
