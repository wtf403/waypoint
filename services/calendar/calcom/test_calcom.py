import asyncio, copy, json, sys, unittest
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"runtime"))
from calcom_calendar import CalendarBoard, Grant, SCOPES, ORIGIN, register_calendar_tool, _local, _zone, ProviderError
from datetime import date
UTC=timezone.utc
OWNER="synthetic-owner"
GRANT=Grant(OWNER,17,"synthetic-revision",SCOPES,"Europe/Berlin",True)
NOW=datetime(2030,4,15,7,tzinfo=UTC)
def success(data, **kw): return {"status":"success","data":data,**kw}
def booking(uid,title,start,end,status="accepted",host=17):
    return dict(uid=uid,title=title,start=start,end=end,status=status,
                hosts=[{"id":host,"email":"private-host@example.invalid"}],
                attendees=[{"email":"private-guest@example.invalid"}],meetingUrl="https://private.invalid",description="not for UI")
def fixtures():
    return {
      "/v2/me": success({"id":17,"email":"private-profile@example.invalid"}),
      "/v2/calendars":success({"connectedCalendars":[{"calendars":[
        {"credentialId":81,"externalId":"private@example.invalid","name":"private@example.invalid","integration":"google_calendar","isSelected":True},
        {"credentialId":82,"externalId":"other,calendar@example.invalid","integration":"office365_calendar","isSelected":True},
        {"credentialId":83,"externalId":"notselected","integration":"apple_calendar","isSelected":False}
      ]}]}),
      "/v2/calendars/busy-times":success([
        {"start":"2030-04-14T21:30:00Z","end":"2030-04-15T00:30:00Z","source":"private@example.invalid"},
        {"start":"2030-04-15T00:00:00Z","end":"2030-04-15T01:00:00Z","source":"no attribution"},
        {"start":"2030-04-15T21:00:00Z","end":"2030-04-15T22:00:00Z","source":"no attribution"},
      ]),
      "/v2/bookings":success([
        booking("one","Fictional consultation","2030-04-15T08:00:00Z","2030-04-15T09:00:00Z"),
        booking("two","Fictional pending","2030-04-15T09:30:00Z","2030-04-15T10:00:00Z","pending"),
        booking("foreign","No access to this title","2030-04-15T09:00:00Z","2030-04-15T10:00:00Z",host=18),
        booking("cancelled","Not blocking","2030-04-15T09:00:00Z","2030-04-15T10:00:00Z","cancelled"),
        booking("email","person@example.invalid","2030-04-15T10:00:00Z","2030-04-15T11:00:00Z"),
        booking("overlap","Fictional long booking","2030-04-14T20:00:00Z","2030-04-15T01:00:00Z"),
        booking("outside","Outside board","2030-04-22T01:00:00Z","2030-04-22T02:00:00Z"),
      ],pagination={"hasMore":False,"nextCursor":None}),
      "/v2/schedules/default":success({"ownerId":17,"timeZone":"Europe/Berlin","isDefault":True,
          "availability":[{"days":["Monday","Tuesday"],"startTime":"09:00","endTime":"17:00"}],
          "overrides":[{"date":"2030-04-15","startTime":"12:00","endTime":"14:00"}]}),
    }
class Fake:
    def __init__(self):
        self.data=fixtures(); self.calls=[]; self.current=True; self.t=0.; self.paged={}
    def read(self,g,url,q,h,t):
        assert g.owner==GRANT.owner and g.cal_account_id==GRANT.cal_account_id and url.startswith(ORIGIN+"/v2/") and 0<t<=1.2, (g,url,t)
        assert "Authorization" not in h and all(isinstance(k,str) and isinstance(v,str) for k,v in q)
        path=url[len(ORIGIN):];self.calls.append((path,q,h));self.t+=.01
        d=self.paged.get((path,dict(q).get("cursor")),self.data[path])
        if callable(d):d=d()
        if isinstance(d,tuple):return d
        return 200,json.dumps(d).encode()
    def adapter(self,**kwargs):
        return CalendarBoard(resolve_grant=kwargs.pop("resolve_grant",lambda owner: GRANT if owner==OWNER else None),
             still_current=lambda g:self.current,transport=self.read,now=kwargs.pop("now",lambda:NOW),
             monotonic=lambda:self.t,enabled=kwargs.pop("enabled",True),**kwargs)

class BoardTests(unittest.TestCase):
    def setUp(self): self.f=Fake()
    def read(self): return self.f.adapter().read(OWNER)
    def test_01_nominal_projection_fixed_paths(self):
        s,b=self.read();self.assertEqual(s["connection"],"connected")
        self.assertEqual(b["range"],{"fromDate":"2030-04-15","toDateExclusive":"2030-04-22","timeZone":"Europe/Berlin"})
        self.assertEqual(b["coverage"],{"calendars":"complete","busy":"complete","bookings":"partial","schedule":"complete"})
        self.assertEqual([x[0] for x in self.f.calls],["/v2/me","/v2/calendars","/v2/calendars/busy-times","/v2/bookings","/v2/schedules/default"])
        q=self.f.calls[2][1]
        self.assertIn(("dateTo","2030-04-21"),q)
        self.assertEqual([v for k,v in q if k=="calendar"],["81,private@example.invalid","82,other,calendar@example.invalid"])
        self.assertEqual(self.f.calls[3][2]["cal-api-version"],"2026-05-01")
        self.assertEqual(self.f.calls[4][2]["cal-api-version"],"2024-06-11")
        self.assertEqual(b["busy"][0],{"key":"b1","start":"2030-04-14T22:00:00.000Z","end":"2030-04-15T01:00:00.000Z"})
        self.assertEqual(len(b["bookings"]),4)
        self.assertEqual(b["scheduleWindows"][0]["start"],"2030-04-15T10:00:00.000Z")
        self.assertEqual(b["scheduleWindows"][0]["end"],"2030-04-15T12:00:00.000Z")
        for denied in ("private@","example.invalid","notselected","private.invalid","No access","Not blocking","Outside board","description","credentialId"):
            self.assertNotIn(denied,json.dumps(b))
    def test_02_default_off(self):
        self.assertEqual(self.f.adapter(enabled=False).read(OWNER)[0]["connection"],"disconnected");self.assertEqual(self.f.calls,[])
    def test_03_different_owner_and_scope_denial(self):
        self.assertEqual(self.f.adapter().read("other-owner")[0]["connection"],"disconnected")
        self.assertEqual(self.f.adapter(resolve_grant=lambda _:replace(GRANT,scopes=SCOPES|{"BOOKING_WRITE"})).read(OWNER)[0]["connection"],"reauthorize")
        self.assertEqual(self.f.adapter(resolve_grant=lambda _:replace(GRANT,scopes=SCOPES-{"SCHEDULE_READ"})).read(OWNER)[0]["connection"],"reauthorize")
        self.assertEqual(self.f.calls,[])
    def test_04_profile_account_mismatch(self):
        self.f.data["/v2/me"]=success({"id":18})
        self.assertEqual(self.read(),({"schemaVersion":1,"view":"calendar","connection":"reauthorize"},None))
        self.assertEqual(len(self.f.calls),1)
    def test_05_auth_failure_drops_prior_rows(self):
        self.f.data["/v2/bookings"]=(401,b"no access")
        self.assertEqual(self.read()[0]["connection"],"reauthorize");self.assertIsNone(self.read()[1])
    def test_06_revocation_while_reading(self):
        def retire():self.f.current=False;return fixtures()["/v2/calendars"]
        self.f.data["/v2/calendars"]=retire
        self.assertEqual(self.read()[0]["connection"],"reauthorize");self.assertEqual(len(self.f.calls),2)
    def test_07_busy_failure_is_not_empty_available(self):
        self.f.data["/v2/calendars/busy-times"]=(429,b"rate limited")
        s,b=self.read();self.assertEqual(s["connection"],"connected");self.assertEqual(b["coverage"]["busy"],"unavailable");self.assertEqual(b["busy"],[])
    def test_08_empty_selection_not_requested(self):
        for d in self.f.data["/v2/calendars"]["data"]["connectedCalendars"][0]["calendars"]:d["isSelected"]=False
        _,b=self.read();self.assertEqual(b["coverage"]["busy"],"not_requested");self.assertNotIn("/v2/calendars/busy-times",[x[0] for x in self.f.calls])
    def test_09_cap_selection_and_invalid_busy(self):
        r=self.f.data["/v2/calendars"]["data"]["connectedCalendars"][0]["calendars"]
        for i in range(20):r.append({"credentialId":90+i,"externalId":f"x{i}","isSelected":True})
        self.f.data["/v2/calendars/busy-times"]["data"].append({"start":"bad","end":"bad"})
        _,b=self.read();self.assertEqual(b["coverage"]["busy"],"partial")
        self.assertEqual(sum(k=="calendar" for k,v in self.f.calls[2][1]),8)
    def test_10_paging_bound_duplicate_cursor_and_partial(self):
        p=self.f.data["/v2/bookings"];p["pagination"]={"hasMore":True,"nextCursor":"page-two"}
        self.f.paged[("/v2/bookings","page-two")]=copy.deepcopy(p)
        _,b=self.read();self.assertEqual(b["coverage"]["bookings"],"partial")
        self.assertEqual(len(b["bookings"]),4);self.assertEqual(sum(x[0]=="/v2/bookings" for x in self.f.calls),2)
    def test_11_oversize_and_duplicate_json(self):
        self.f.data["/v2/calendars"]=(200,b" "*(256*1024+1))
        _,b=self.read();self.assertEqual(b["coverage"]["calendars"],"unavailable")
        self.f.data["/v2/calendars"]=(200,b'{"status":"success","status":"error","data":[]}')
        _,b=self.read();self.assertEqual(b["coverage"]["calendars"],"unavailable")
    def test_12_dst_ambiguity_and_week_bounds(self):
        z=_zone("Europe/Berlin")
        for d,t in [(date(2030,3,31),"02:30"),(date(2030,10,27),"02:30")]:
            with self.assertRaises(ProviderError):_local(d,t,z)
        self.f.data["/v2/calendars/busy-times"]=success([])
        self.f.data["/v2/bookings"]=success([],pagination={"hasMore":False,"nextCursor":None})
        self.f.data["/v2/schedules/default"]={"status":"error","data":None}
        _,b=self.f.adapter(now=lambda:datetime(2030,3,29,10,tzinfo=UTC)).read(OWNER)
        self.assertEqual(b["range"]["toDateExclusive"],"2030-04-05")
        self.assertEqual(b["coverage"]["schedule"],"unavailable")
    def test_13_wrong_schedule_owner(self):
        self.f.data["/v2/schedules/default"]["data"]["ownerId"]=18
        _,b=self.read();self.assertEqual(b["coverage"]["schedule"],"unavailable");self.assertEqual(b["scheduleWindows"],[])
    def test_14_limited_budget(self):
        def delayed():
            self.f.t+=7
            return fixtures()["/v2/calendars"]
        self.f.data["/v2/calendars"]=delayed
        self.assertEqual(self.read()[0]["connection"],"unavailable")
        self.assertEqual(len(self.f.calls),2)
    def test_15_strict_lease_and_title_opt_in(self):
        self.f.current="truthy stale value"
        self.assertEqual(self.read()[0]["connection"],"reauthorize")
        self.f.current=True
        self.assertEqual(self.f.adapter(enabled=1).read(OWNER)[0]["connection"],"disconnected")
        self.assertEqual(self.f.adapter(resolve_grant=lambda _:replace(GRANT,scopes=set(SCOPES))).read(OWNER)[0]["connection"],"reauthorize")
        _,b=self.f.adapter(resolve_grant=lambda _:replace(GRANT,show_booking_titles=False)).read(OWNER)
        self.assertEqual({x["title"] for x in b["bookings"]},{"Cal.com booking"})
    def test_16_real_mcp_sdk_metadata_only(self):
        try:from mcp.server.mcpserver import MCPServer
        except ImportError:self.skipTest("Run with exact isolated MCP preflight venv")
        async def run():
            server=MCPServer("calcom-synthetic")
            register_calendar_tool(server, owner_context=lambda:OWNER,calendar=self.f.adapter())
            tools=await server.list_tools()
            self.assertEqual(len(tools),1)
            tool=tools[0].model_dump(by_alias=True,exclude_none=True)
            self.assertEqual(tool["_meta"]["ui"]["visibility"],["app"])
            self.assertTrue(tool["annotations"]["readOnlyHint"])
            self.assertEqual(tool["inputSchema"]["properties"],{})
            result=(await server.call_tool("waypoint.calendar_board",{})).model_dump(by_alias=True,exclude_none=True)
            self.assertEqual(result["structuredContent"],{"schemaVersion":1,"view":"calendar","connection":"connected"})
            self.assertNotIn("Fictional consultation",json.dumps(result["structuredContent"]))
            self.assertNotIn("Fictional consultation",json.dumps(result["content"]))
            self.assertIn("Fictional consultation",json.dumps(result["_meta"]))
            (Path(__file__).resolve().parent/"synthetic-mcp-result.json").write_text(json.dumps(result))
            server2=MCPServer("calcom-inert")
            register_calendar_tool(server2)
            denied=(await server2.call_tool("waypoint.calendar_board",{})).model_dump(by_alias=True,exclude_none=True)
            self.assertEqual(denied["structuredContent"]["connection"],"disconnected");self.assertNotIn("_meta",denied)
        asyncio.run(run())
if __name__=="__main__":unittest.main(verbosity=2)
